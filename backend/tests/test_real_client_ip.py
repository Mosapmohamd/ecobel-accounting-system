"""On Railway (TRUST_X_REAL_IP=true) rate limits key on the X-Real-IP the
edge sets, so every visitor keeps their own limit even though all requests
arrive from the proxy; with the setting off (the default) the header is
ignored, so a client can't choose its own address."""
import itertools
import os
import sys
import tempfile

if "app.database" not in sys.modules:
    os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'test.db')}"
    os.environ.pop("SECRET_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402
from app.client_ip import RealClientIPMiddleware  # noqa: E402
from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.routers.auth_router import limiter  # noqa: E402

models.Base.metadata.create_all(bind=engine)
_users = (f"0109200{n:04d}" for n in itertools.count())


@pytest.fixture(autouse=True)
def fresh_limits():
    limiter.reset()
    limiter.enabled = True
    yield
    limiter.reset()


def edge(enabled=True):
    # Every request reaches the app from the proxy's own (private) address.
    return TestClient(RealClientIPMiddleware(app, enabled=enabled), client=("100.64.3.9", 40000))


def attempt(client, headers):
    # A fresh user each time, so only the per-address limit can trip.
    user = next(_users)
    return client.post("/auth/login", data={"username": user, "password": "wrong-pass-1"}, headers=headers).status_code


def test_each_visitor_behind_the_edge_keeps_their_own_limit():
    c = edge()
    assert [attempt(c, {"X-Real-IP": "203.0.113.20"}) for _ in range(6)] == [401] * 5 + [429]
    assert attempt(c, {"X-Real-IP": "203.0.113.21"}) == 401


def test_off_by_default_the_header_cannot_pick_an_address():
    c = edge(enabled=False)
    assert [attempt(c, {"X-Real-IP": f"203.0.113.{100 + n}"}) for n in range(6)] == [401] * 5 + [429]


@pytest.mark.parametrize("headers", [
    {"X-Real-IP": "not-an-ip"},
    {"X-Real-IP": "203.0.113.5, 6.6.6.6"},
    [("X-Real-IP", "198.51.100.1"), ("X-Real-IP", "198.51.100.2")],
])
def test_malformed_or_repeated_header_counts_against_the_proxy_address(headers):
    c = edge()
    assert [attempt(c, headers) for _ in range(6)] == [401] * 5 + [429]
