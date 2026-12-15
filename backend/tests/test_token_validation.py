"""Staff tokens: only a valid, unexpired HS256 token signed with this
service's key, of type "staff", for an existing user is accepted."""
import base64
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient


def _b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def unsigned(claims: dict) -> str:
    """A token with "alg": "none" and no signature."""
    return f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(claims)}."


CASES = ["alg none", "wrong key", "expired", "wrong type", "no subject", "HS512 instead of HS256", "garbage"]


def bad_tokens(sub: str, kind: str, key: str, alg: str):
    future = int(time.time()) + 3600
    return {
        "alg none": unsigned({"sub": sub, "type": kind, "exp": future}),
        "wrong key": jwt.encode({"sub": sub, "type": kind, "exp": future}, "another-secret-of-adequate-length-123456", algorithm=alg),
        "expired": jwt.encode({"sub": sub, "type": kind, "exp": int(time.time()) - 10}, key, algorithm=alg),
        "wrong type": jwt.encode({"sub": sub, "type": "other", "exp": future}, key, algorithm=alg),
        "no subject": jwt.encode({"type": kind, "exp": future}, key, algorithm=alg),
        "HS512 instead of HS256": jwt.encode({"sub": sub, "type": kind, "exp": future}, key + key, algorithm="HS512"),
        "garbage": "not.a.token",
    }

from app import auth, models  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
STAFF = "token_check_staff"


@pytest.fixture(scope="module", autouse=True)
def staff_user():
    db = SessionLocal()
    if not db.query(models.User).filter_by(username=STAFF).first():
        db.add(models.User(username=STAFF, hashed_password=auth.hash_password("Token#Pass1")))
        db.commit()
    db.close()


def products(token):
    return client.get("/products/", headers={"Authorization": f"Bearer {token}"}).status_code


def test_a_valid_token_is_accepted():
    assert products(auth.create_access_token({"sub": STAFF})) == 200


@pytest.mark.parametrize("case", CASES)
def test_forged_or_stale_tokens_are_refused(case):
    assert products(bad_tokens(STAFF, "staff", auth.SECRET_KEY, auth.ALGORITHM)[case]) == 401


def test_a_customer_token_is_not_a_staff_session():
    assert products(jwt.encode({"sub": STAFF, "type": "customer", "exp": int(time.time()) + 60}, auth.SECRET_KEY, algorithm=auth.ALGORITHM)) == 401
