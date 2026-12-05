"""HTTP smoke tests. Run without the data pack."""
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    h = client.get("/api/health").json()
    assert h["ok"] is True
    assert h["rules_version"] and h["data_version"]  # which rules and which data answer (audit)


def test_read_booklet_mock():
    r = client.post("/api/read-booklet", files=[("pages", ("p1.jpg", b"fake", "image/jpeg"))])
    assert r.status_code == 200
    assert r.json()[0]["vaccine"] == "herpes_zoster"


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
