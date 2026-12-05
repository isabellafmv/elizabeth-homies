"""Scrubber layers 2 and 3 (docs/counter-assistant.md §3.3) and fail-closed.
Fakes stand in for the local models, so this runs anywhere; the real GLiNER test
runs only where the model is cached (python scripts/fetch_models.py)."""
import pytest

from assistant import detect, rewrite, service
from assistant.detect import Span, apply
from assistant.models import PrepareRequest

Q = "Ihr Mann Hans Brunner arbeitet bei der Migros. Warum ist RSV nicht gedeckt?"


class FakeDetector:
    name = "fake"

    def detect(self, text):
        out = []
        for word, kind in (("Hans Brunner", "NAME"), ("Migros", "ORG")):
            i = text.find(word)
            if i >= 0:
                out.append(Span(i, i + len(word), kind))
        return out


class LeakyRewriter:
    """A rewrite that puts personal data back in: layers 1-2 must catch it again."""
    name = "fake"

    def rewrite(self, q):
        return f"Hans Brunner (geb. 02.08.1959) fragt: {q}"


def unavailable(exc):
    def f():
        raise exc("down")
    return f


@pytest.fixture
def layer2(monkeypatch):
    monkeypatch.setenv("ASSISTANT_DETECTOR", "fake")
    monkeypatch.setattr(detect, "detector", lambda: FakeDetector())


def layers_of(r):
    return {x.layer: (x.status, x.hits) for x in r.layers}


def test_layer2_removes_what_the_session_does_not_know(layer2):
    r = service.prepare(PrepareRequest(question=Q))
    assert "Hans" not in r.outgoing_text and "Migros" not in r.outgoing_text
    assert "[NAME]" in r.outgoing_text and "[ORG]" in r.outgoing_text
    assert layers_of(r)[2] == ("applied", 2) and r.token
    kinds = {x.kind for x in r.redactions}
    assert {"NAME", "ORG"} <= kinds
    for x in r.redactions:
        assert r.outgoing_text[x.start:x.end].startswith("[")


def test_layers_off_by_default(monkeypatch):
    monkeypatch.delenv("ASSISTANT_DETECTOR", raising=False)
    monkeypatch.delenv("ASSISTANT_REWRITER", raising=False)
    r = service.prepare(PrepareRequest(question=Q))
    assert layers_of(r)[2][0] == "off" and layers_of(r)[3][0] == "off" and r.token


def test_configured_detector_down_fails_closed(monkeypatch):
    monkeypatch.setenv("ASSISTANT_DETECTOR", "gliner")
    monkeypatch.setattr(detect, "detector", unavailable(detect.DetectorUnavailable))
    r = service.prepare(PrepareRequest(question=Q))
    assert r.token is None  # preview only: nothing can be sent
    assert r.message.template == "assistant_layer_unavailable" and r.message.params == {"layer": 2}
    assert layers_of(r)[2][0] == "unavailable"


def test_rewrite_output_goes_through_layers_1_and_2_again(layer2, monkeypatch):
    monkeypatch.setenv("ASSISTANT_REWRITER", "fake")
    monkeypatch.setattr(rewrite, "rewriter", lambda: LeakyRewriter())
    r = service.prepare(PrepareRequest(question=Q))
    assert "Hans" not in r.outgoing_text and "1959" not in r.outgoing_text, r.outgoing_text
    assert layers_of(r)[3][0] == "applied" and r.token


def test_configured_rewriter_down_fails_closed(layer2, monkeypatch):
    monkeypatch.setenv("ASSISTANT_REWRITER", "ollama")
    monkeypatch.setattr(rewrite, "rewriter", unavailable(rewrite.RewriterUnavailable))
    r = service.prepare(PrepareRequest(question=Q))
    assert r.token is None and layers_of(r)[3][0] == "unavailable"
    assert "Hans" not in r.outgoing_text  # the preview still shows the layer 1+2 result


def test_rewriter_never_runs_when_layer2_is_down(monkeypatch):
    monkeypatch.setenv("ASSISTANT_DETECTOR", "gliner")
    monkeypatch.setattr(detect, "detector", unavailable(detect.DetectorUnavailable))
    monkeypatch.setenv("ASSISTANT_REWRITER", "fake")
    monkeypatch.setattr(rewrite, "rewriter", lambda: pytest.fail("rewriter called on unscrubbed text"))
    r = service.prepare(PrepareRequest(question=Q))
    assert r.token is None and layers_of(r)[3][0] == "unavailable"


def test_rewriter_must_be_local():
    with pytest.raises(rewrite.RewriterUnavailable):
        rewrite.OllamaRewriter(url="https://api.example.com")
    rewrite.OllamaRewriter(url="http://localhost:11434")  # allowed


def test_unreachable_ollama_is_unavailable():
    rw = rewrite.OllamaRewriter(url="http://127.0.0.1:9")  # nothing listens on port 9
    with pytest.raises(rewrite.RewriterUnavailable):
        rw.rewrite("Warum ist RSV nicht gedeckt?")


def test_apply_never_touches_placeholders():
    text = "[NAME] und Hans"
    out, hits = apply(text, [Span(0, 6, "NAME"), Span(11, 15, "NAME")])
    assert out == "[NAME] und [NAME]" and hits == 1


def test_detector_keeps_public_bodies():
    assert {"bag", "rsv", "okp"} <= detect.KEEP


# --- the real local model, where it is cached ----------------------------------------

def _gliner():
    try:
        return detect.GlinerDetector()
    except detect.DetectorUnavailable:
        return None


@pytest.mark.parametrize("text,gone", [
    (Q, ["Hans Brunner", "Migros"]),
    ("Le Dr Vuillème de la rue des Parcs dit que sa fille Sophie est enceinte. Pourquoi le VRS n'est-il pas remboursé ?",
     ["Vuillème", "rue des Parcs", "Sophie"]),
])
def test_gliner_on_this_machine(text, gone):
    det = _gliner()
    if det is None:
        pytest.skip("GLiNER not cached here: python scripts/fetch_models.py")
    out, _ = apply(text, det.detect(text))
    for g in gone:
        assert g not in out, out
    assert "RSV" in out or "VRS" in out  # the question survives
