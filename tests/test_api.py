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
