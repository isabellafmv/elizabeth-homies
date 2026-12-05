"""HTTP smoke tests. Run without the data pack."""
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["ok"] is True


def test_read_booklet_mock():
    r = client.post("/read-booklet", files=[("pages", ("p1.jpg", b"fake", "image/jpeg"))])
    assert r.status_code == 200
    assert r.json()[0]["vaccine"] == "herpes_zoster"


def test_responses_are_never_cached():
    assert client.get("/health").headers["cache-control"] == "no-store"


def test_api_code_has_no_logging_or_file_writes():
    """api/PRIVACY.md: nothing about the patient is logged or written to disk."""
    from pathlib import Path
    for f in Path(__file__).resolve().parents[1].joinpath("api").glob("*.py"):
        src = f.read_text()
        for banned in ("import logging", "print(", "open(", "write_text(", "write_bytes("):
            assert banned not in src, f"{f.name} contains {banned!r}"
