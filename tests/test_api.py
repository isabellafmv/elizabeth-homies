"""HTTP smoke tests. Run without the data pack."""
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    h = client.get("/api/health").json()
    assert h["ok"] is True
    assert h["rules_version"] and h["data_version"]  # which rules and which data answer (audit)


def test_health_pharmacy_from_install(monkeypatch):
    # set once at installation; absent -> null, the UI asks for the canton
    monkeypatch.delenv("PHARMACY_CANTON", raising=False)
    assert client.get("/api/health").json()["pharmacy"] is None
    monkeypatch.setenv("PHARMACY_CANTON", " ne ")
    monkeypatch.setenv("PHARMACY_NAME", "Apotheke am See")
    assert client.get("/api/health").json()["pharmacy"] == {"canton": "NE", "name": "Apotheke am See"}


def test_read_booklet_mock():
    r = client.post("/api/read-booklet", files=[("pages", ("p1.jpg", b"fake", "image/jpeg"))])
    assert r.status_code == 200
    assert r.json()["entries"][0]["vaccine"] == "herpes_zoster"
    assert r.json()["person"] is None


def test_read_booklet_samples_returns_person_and_entries(monkeypatch):
    monkeypatch.setenv("READER", "samples")
    monkeypatch.setenv("READER_SAMPLE", "B2")
    body = client.post("/api/read-booklet", files=[("pages", ("p1.jpg", b"fake", "image/jpeg"))]).json()
    assert body["person"]["birth_date"] == "1959-08-02"
    assert "last_name" not in body["person"] and "canton" not in body["person"]
    assert any("wrong_page" in e["flags"] for e in body["entries"])


def test_read_booklet_failure_is_an_error_without_patient_data(monkeypatch):
    class Broken:
        def read(self, images):
            raise RuntimeError("Ollama down: Pierre-Alain Rochat")
    monkeypatch.setattr("api.main.get_reader", lambda: Broken())
    r = client.post("/api/read-booklet", files=[("pages", ("p1.jpg", b"fake", "image/jpeg"))])
    assert r.status_code == 502 and r.json() == {"detail": "read_failed"}


def test_responses_are_never_cached():
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_api_code_has_no_logging_or_file_writes():
    """api/PRIVACY.md: nothing about the patient is logged or written to disk."""
    from pathlib import Path
    for f in Path(__file__).resolve().parents[1].joinpath("api").glob("*.py"):
        src = f.read_text()
        for banned in ("import logging", "print(", "open(", "write_text(", "write_bytes("):
            assert banned not in src, f"{f.name} contains {banned!r}"


def test_one_process_serves_the_built_web_app(tmp_path, monkeypatch):
    """With web/dist present, / is the UI and the API stays under /api."""
    import importlib

    import api.main
    (tmp_path / "index.html").write_text("<!doctype html><title>navigator</title>")
    monkeypatch.setenv("WEB_DIST", str(tmp_path))
    try:
        one = TestClient(importlib.reload(api.main).app)
        assert "navigator" in one.get("/").text
        assert one.get("/api/health").json()["ok"] is True
        assert one.get("/docs").status_code == 200
    finally:
        monkeypatch.delenv("WEB_DIST")
        importlib.reload(api.main)


def test_no_cors_by_default():
    r = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers
