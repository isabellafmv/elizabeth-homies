"""The question catalogue (tests/assistant_eval.yaml), offline part: every question goes where
it must, and same-visit questions get the rules' answer, never a model's. The live part
(does the model say "I don't know" when it should?) is scripts/eval_assistant.py."""
from pathlib import Path

import pytest
import yaml

from assistant import service
from assistant.models import PrepareRequest
from assistant.route import route

CATALOGUE = yaml.safe_load((Path(__file__).with_name("assistant_eval.yaml")).read_text())["questions"]


@pytest.mark.parametrize("case", CATALOGUE, ids=[c["q"][:40] for c in CATALOGUE])
def test_route(case):
    r = route(case["q"])
    assert r.route == case["route"]
    if case["route"] == "rules":
        assert r.topic == case["topic"]


def test_catalogue_has_unanswerable_questions():
    model = [c for c in CATALOGUE if c["route"] == "model"]
    assert sum(not c["answerable"] for c in model) >= len(model) // 3


def _prep(q):
    return service.prepare(PrepareRequest(question=q, canton="ZH"))


def test_two_vaccines_named_get_every_pair_from_the_rules():
    p = _prep("Kann ich Grippe mit Gürtelrose impfen?")
    assert p.route == "rules" and p.outgoing_text is None and p.token is None  # nothing can be sent
    assert [(set(n.vaccines), n.outcome, n.reason.template) for n in p.coadministration] == [
        ({"influenza", "herpes_zoster"}, "same_visit_ok", "coadmin_flu_hz")]
    assert all(c.doc_id == "D01" and c.page == 43 for c in p.coadministration[0].citations)


def test_unlisted_pair_gets_the_general_rule_with_its_source():
    p = _prep("kann ich influenze mit covid impfen")
    assert p.message.template == "assistant_coadmin_pairs"
    assert [(n.outcome, n.reason.template) for n in p.coadministration] == [
        ("same_visit_ok", "coadmin_general_non_live")]
    assert {(c.doc_id, c.page) for c in p.coadministration[0].citations} == {("D01", 43)}


def test_no_vaccine_named_lists_the_sourced_pairs():
    p = _prep("Was kann ich zusammen impfen?")
    assert p.message.template == "assistant_coadmin_known_pairs"
    assert p.coadministration and all(n.outcome == "same_visit_ok" and n.citations for n in p.coadministration)


def test_why_question_is_not_a_rule_question():
    assert route("Warum werden Grippe und Covid im Herbst empfohlen?").route == "model"
