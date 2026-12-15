"""Security and audit events: staff sign-ins, denied requests, and every
change a staff member makes are logged as JSON lines, without passwords."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import auth, models  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
STAFF, PASSWORD = "audit_log_staff", "Audit#Pass123"


@pytest.fixture(scope="module", autouse=True)
def staff_user():
    db = SessionLocal()
    if not db.query(models.User).filter_by(username=STAFF).first():
        db.add(models.User(username=STAFF, hashed_password=auth.hash_password(PASSWORD)))
        db.commit()
    db.close()


@pytest.fixture
def events(caplog):
    logger = logging.getLogger("ecobel.security")
    logger.addHandler(caplog.handler)
    caplog.clear()
    yield lambda: [json.loads(r.getMessage()) for r in caplog.records if r.name == "ecobel.security"]
    logger.removeHandler(caplog.handler)


def staff_headers():
    token = auth.create_access_token(data={"sub": STAFF, "type": "staff"})
    return {"Authorization": f"Bearer {token}"}


def test_failed_login_does_not_log_what_was_typed(events, caplog):
    r = client.post("/auth/login", data={"username": "Wrong#Guess99", "password": "x"})
    assert r.status_code == 401
    (e,) = [e for e in events() if e["event"] == "login.failed"]
    assert e["actor"] == "staff" and len(e["subject"]) == 12
    # a password typed into the username box must not land in the logs
    assert "Wrong#Guess99" not in caplog.text and "wrong#guess99" not in caplog.text
    assert not [e for e in events() if e["event"] == "access.denied"]


def test_successful_login_is_logged_with_username(events, caplog):
    r = client.post("/auth/login", data={"username": STAFF, "password": PASSWORD})
    assert r.status_code == 200
    (e,) = [e for e in events() if e["event"] == "login.succeeded"]
    assert e["user"] == STAFF
    assert PASSWORD not in caplog.text and r.json()["access_token"] not in caplog.text


def test_staff_change_is_audited(events):
    r = client.delete("/products/999999", headers=staff_headers())
    (e,) = [e for e in events() if e["event"] == "admin.action"]
    assert e == {**e, "user": STAFF, "method": "DELETE", "path": "/products/999999", "status": r.status_code}


def test_staff_reads_are_not_audited(events):
    assert client.get("/products/", headers=staff_headers()).status_code == 200
    assert events() == []


def test_denied_request_is_logged_without_a_user(events):
    r = client.delete("/products/1", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401
    assert [e["event"] for e in events()] == ["access.denied"]
