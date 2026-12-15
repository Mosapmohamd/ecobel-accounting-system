"""Oversized request bodies are refused with 413 before they are read into
memory — with or without a Content-Length — and normal requests pass."""
import os
import sys
import tempfile

if "app.database" not in sys.modules:
    os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'test.db')}"
    os.environ.pop("SECRET_KEY", None)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402
from app.database import engine  # noqa: E402
from app.main import FRONTEND_ORIGINS, app  # noqa: E402
from app.security import BodySizeLimitMiddleware  # noqa: E402

models.Base.metadata.create_all(bind=engine)
client = TestClient(app)
LIMIT = 6_000_000


def test_declared_body_over_the_limit_is_refused_unread():
    r = client.post("/auth/login", content=b"x" * (LIMIT + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["detail"] == BodySizeLimitMiddleware.MESSAGE


def test_413_carries_cors_headers_so_the_browser_can_show_it():
    origin = FRONTEND_ORIGINS[0]
    r = client.post("/auth/login", content=b"x" * (LIMIT + 1),
                    headers={"Content-Type": "application/json", "Origin": origin})
    assert r.status_code == 413
    assert r.headers.get("access-control-allow-origin") == origin


def test_chunked_body_is_cut_off_at_the_limit():
    sent = 0

    def chunks():  # no Content-Length: counted as it arrives
        nonlocal sent
        for _ in range(200):
            sent += 64_000
            yield b"y" * 64_000

    r = client.post("/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["detail"] == BodySizeLimitMiddleware.MESSAGE


def test_body_within_the_limit_passes():
    inner = FastAPI()

    @inner.post("/echo")
    async def echo(request: Request):
        return {"n": len(await request.body())}

    c = TestClient(BodySizeLimitMiddleware(inner, max_bytes=1000))
    assert c.post("/echo", content=b"z" * 1000).json() == {"n": 1000}


def test_normal_api_request_is_unaffected():
    r = client.get("/")
    assert r.status_code == 200
