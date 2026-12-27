"""Settings → Staff: admins manage the accounts that sign in to the dashboard.
Admin only; the last admin and your own account are protected."""
import pytest
from fastapi.testclient import TestClient

from app import auth, models
from app.database import SessionLocal
from app.main import app
from app.routers import staff_accounts
from app.routers.auth_router import limiter

client = TestClient(app)
PASSWORD = "Staff#Pass12345"
ADMIN, ORDERS = "sa_admin", "sa_orders"


@pytest.fixture(scope="module", autouse=True)
def seed():
    db = SessionLocal()
    for username, role in ((ADMIN, "admin"), (ORDERS, "orders")):
        if not db.query(models.User).filter_by(username=username).first():
            db.add(models.User(username=username, hashed_password=auth.hash_password(PASSWORD), role=role))
    db.commit()
    db.close()


@pytest.fixture(autouse=True)
def no_ip_limit():
    limiter.reset()
    limiter.enabled = False
    yield
    limiter.enabled = True
    limiter.reset()


def headers(username):
    return {"Authorization": f"Bearer {auth.create_access_token(data={'sub': username})}"}


def user_id(username):
    db = SessionLocal()
    try:
        return db.query(models.User).filter_by(username=username).one().id
    finally:
        db.close()


def create(username, role="orders", password=PASSWORD, full_name=None, who=ADMIN):
    body = {"username": username, "password": password, "role": role}
    if full_name is not None:
        body["full_name"] = full_name
    return client.post("/staff/", json=body, headers=headers(who))


def login(username, password):
    return client.post("/auth/login", data={"username": username, "password": password})


def test_only_admins_reach_staff_accounts():
    assert client.get("/staff/").status_code == 401
    assert client.get("/staff/", headers=headers(ORDERS)).status_code == 403
    assert client.post("/staff/", json={}, headers=headers(ORDERS)).status_code == 403
    assert client.get("/staff/", headers=headers(ADMIN)).status_code == 200


def test_admin_creates_an_orders_account_that_can_sign_in():
    r = create("sara", full_name="  سارة  ")
    assert r.status_code == 201
    body = r.json()
    assert body["username"] == "sara" and body["role"] == "orders" and body["full_name"] == "سارة"
    assert "password" not in body and "hashed_password" not in body

    signed_in = login("sara", PASSWORD)
    assert signed_in.status_code == 200 and signed_in.json()["role"] == "orders"


def test_the_list_never_exposes_passwords():
    create("lister")
    rows = client.get("/staff/", headers=headers(ADMIN)).json()
    assert any(r["username"] == "lister" for r in rows)
    for row in rows:
        assert set(row) == {"id", "username", "full_name", "role", "permissions", "created_at"}


def test_username_and_password_rules():
    assert create("sara").status_code == 400                       # already taken
    assert create("SARA").status_code == 422                       # upper case: refused, not a second account
    assert create("ab").status_code == 422                         # too short
    assert create("has space").status_code == 422
    assert create("newbie", password="short").status_code == 422
    assert create("newbie", password="x" * 80).status_code == 422  # bcrypt would cut it at 72 bytes
    assert create("newbie", role="owner").status_code == 422
    # A name taken in another case can't sneak in either (accounts made before this page).
    db = SessionLocal()
    db.add(models.User(username="Legacy_Name", hashed_password=auth.hash_password(PASSWORD)))
    db.commit()
    db.close()
    assert create("legacy_name").status_code == 400


def test_role_and_name_changes_apply_to_the_next_request():
    create("omar")
    uid = user_id("omar")
    h = headers("omar")
    assert client.get("/products/", headers=h).status_code == 403

    r = client.patch(f"/staff/{uid}", json={"role": "admin", "full_name": "عمر"}, headers=headers(ADMIN))
    assert r.status_code == 200 and r.json()["role"] == "admin" and r.json()["full_name"] == "عمر"
    assert client.get("/products/", headers=h).status_code == 200

    assert client.patch(f"/staff/{uid}", json={"role": None}, headers=headers(ADMIN)).status_code == 422
    assert client.patch(f"/staff/{uid}", json={"role": "owner"}, headers=headers(ADMIN)).status_code == 422
    assert client.patch("/staff/nope", json={"role": "orders"}, headers=headers(ADMIN)).status_code == 404


def test_you_cannot_change_your_own_role():
    r = client.patch(f"/staff/{user_id(ADMIN)}", json={"role": "orders"}, headers=headers(ADMIN))
    assert r.status_code == 400
    # Renaming yourself is fine.
    ok = client.patch(f"/staff/{user_id(ADMIN)}", json={"full_name": "مدير"}, headers=headers(ADMIN))
    assert ok.status_code == 200


def test_reset_password_replaces_the_old_one():
    create("nour")
    uid = user_id("nour")
    assert client.post(f"/staff/{uid}/password", json={"password": "short"}, headers=headers(ADMIN)).status_code == 422
    assert client.post(f"/staff/{uid}/password", json={"password": "Brand#New12345"}, headers=headers(ADMIN)).status_code == 204
    assert login("nour", PASSWORD).status_code == 401
    assert login("nour", "Brand#New12345").status_code == 200
    assert client.post("/staff/nope/password", json={"password": "Brand#New12345"}, headers=headers(ADMIN)).status_code == 404


def test_deleted_account_stops_working_at_once():
    create("temp")
    uid = user_id("temp")
    h = headers("temp")
    assert client.get("/online-orders/", headers=h).status_code == 200
    assert client.delete(f"/staff/{uid}", headers=headers(ADMIN)).status_code == 204
    assert client.get("/online-orders/", headers=h).status_code == 401
    assert login("temp", PASSWORD).status_code == 401
    assert client.delete(f"/staff/{uid}", headers=headers(ADMIN)).status_code == 404


def test_you_cannot_delete_yourself():
    assert client.delete(f"/staff/{user_id(ADMIN)}", headers=headers(ADMIN)).status_code == 400
    assert client.get("/staff/", headers=headers(ADMIN)).status_code == 200


def test_the_last_admin_is_protected(monkeypatch):
    create("second_admin", role="admin")
    uid = user_id("second_admin")
    monkeypatch.setattr(staff_accounts, "_admin_count", lambda db: 1)
    assert client.patch(f"/staff/{uid}", json={"role": "orders"}, headers=headers(ADMIN)).status_code == 400
    assert client.delete(f"/staff/{uid}", headers=headers(ADMIN)).status_code == 400
    monkeypatch.undo()
    # With another admin around, both are allowed.
    assert client.patch(f"/staff/{uid}", json={"role": "orders"}, headers=headers(ADMIN)).status_code == 200
    assert client.delete(f"/staff/{uid}", headers=headers(ADMIN)).status_code == 204


def test_viewer_accounts_need_pages_and_know_the_valid_ones():
    h = headers(ADMIN)
    base = {"username": "watcher", "password": "Strong#Pass123", "role": "viewer"}
    assert client.post("/staff/", json=base, headers=h).status_code == 422  # no pages
    assert client.post("/staff/", json={**base, "permissions": ["nope"]}, headers=h).status_code == 422
    r = client.post("/staff/", json={**base, "permissions": ["products", "products", "finance"]}, headers=h)
    assert r.status_code == 201 and r.json()["permissions"] == ["products", "finance"]
    # Pages mean nothing for other roles: dropped, never stored.
    r = client.post("/staff/", json={**base, "username": "boss2", "role": "admin", "permissions": ["finance"]}, headers=h)
    assert r.status_code == 201 and r.json()["permissions"] == []


def test_changing_pages_and_roles_of_an_account():
    h = headers(ADMIN)
    uid = create("changer").json()["id"]  # an orders account
    assert client.patch(f"/staff/{uid}", json={"role": "viewer"}, headers=h).status_code == 400  # no pages yet
    r = client.patch(f"/staff/{uid}", json={"role": "viewer", "permissions": ["reviews"]}, headers=h)
    assert r.status_code == 200 and r.json()["role"] == "viewer" and r.json()["permissions"] == ["reviews"]
    r = client.patch(f"/staff/{uid}", json={"permissions": ["coupons", "reviews"]}, headers=h)
    assert r.json()["permissions"] == ["coupons", "reviews"]
    r = client.patch(f"/staff/{uid}", json={"role": "orders"}, headers=h)  # leaving viewer clears the pages
    assert r.json()["role"] == "orders" and r.json()["permissions"] == []
    assert client.patch(f"/staff/{uid}", json={"permissions": None}, headers=h).status_code == 422
