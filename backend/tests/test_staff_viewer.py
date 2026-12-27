"""The read-only "viewer" role: the pages an admin ticks can be READ, never
changed; everything else answers 403. Admin and orders accounts are unchanged."""
import re

import pytest
from fastapi.testclient import TestClient

from app import auth, models
from app.database import SessionLocal
from app.main import app
from app.routers.auth_router import limiter

client = TestClient(app)
PASSWORD = "Viewer#Pass123"
NO_ROLE_NEEDED = {"/", "/auth/login", "/auth/me"}


def make(username, role, permissions=""):
    db = SessionLocal()
    if not db.query(models.User).filter_by(username=username).first():
        db.add(models.User(username=username, hashed_password=auth.hash_password(PASSWORD), role=role, permissions=permissions))
        db.commit()
    db.close()


@pytest.fixture(autouse=True)
def no_login_limit():
    limiter.reset()
    limiter.enabled = False
    yield
    limiter.enabled = True
    limiter.reset()


@pytest.fixture(scope="module", autouse=True)
def accounts():
    make("v_admin", "admin")
    make("v_products", "viewer", "products")
    make("v_orders_view", "viewer", "online_orders")
    make("v_orders_role", "orders")


def headers(username):
    return {"Authorization": f"Bearer {auth.create_access_token(data={'sub': username})}"}


def test_viewer_reads_only_the_ticked_pages():
    h = headers("v_products")
    assert client.get("/products/", headers=h).status_code == 200
    assert client.get("/categories/", headers=h).status_code == 200  # the products page lists categories
    assert client.get("/finance/entries", headers=h).status_code == 403
    assert client.get("/online-orders/", headers=h).status_code == 403
    assert client.get("/staff/", headers=h).status_code == 403


def test_viewer_never_writes():
    h = headers("v_products")
    for method, path in (("POST", "/products/"), ("PUT", "/products/x/images/order"), ("PATCH", "/products/x"),
                         ("DELETE", "/products/x"), ("POST", "/inventory/adjust"), ("POST", "/products/x/image")):
        r = client.request(method, path, headers=h, json={})
        assert r.status_code == 403, f"{method} {path} answered {r.status_code} to a viewer"
        assert "للعرض فقط" in r.json()["detail"]


def test_orders_viewer_reads_but_cannot_change_orders():
    h = headers("v_orders_view")
    assert client.get("/online-orders/", headers=h).status_code == 200
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/online-orders/{missing}/returns", headers=h).status_code == 404
    assert client.patch(f"/online-orders/{missing}/status", headers=h, json={"status": "shipped"}).status_code == 403
    assert client.post(f"/online-orders/{missing}/returns", headers=h, json={}).status_code == 403
    assert client.get("/products/", headers=h).status_code == 403


def test_viewer_without_any_page_opens_nothing():
    make("v_empty", "viewer", "")
    h = headers("v_empty")
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in NO_ROLE_NEEDED:
            continue
        concrete = re.sub(r"\{[^}]+\}", "x", path)
        for method in ops:
            assert client.request(method.upper(), concrete, headers=h, json={}).status_code == 403, f"{method} {path}"
            checked += 1
    assert checked > 50


def test_every_page_key_maps_to_real_routers():
    import importlib
    import pkgutil
    from app import routers

    names = {m.name for m in pkgutil.iter_modules(routers.__path__)}
    for page, reads in auth.SECTION_READS.items():
        assert reads and set(reads) <= names, f"{page}: unknown router in {reads}"


def test_existing_roles_are_unchanged():
    assert client.get("/products/", headers=headers("v_admin")).status_code == 200
    h = headers("v_orders_role")
    assert client.get("/online-orders/", headers=h).status_code == 200
    assert client.get("/products/", headers=h).status_code == 403


def test_login_and_me_report_the_pages():
    r = client.post("/auth/login", data={"username": "v_products", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["role"] == "viewer" and r.json()["permissions"] == ["products"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["permissions"] == ["products"]
    admin = client.get("/auth/me", headers=headers("v_admin")).json()
    assert admin["permissions"] == []


def test_pages_change_applies_at_once():
    make("v_switch", "viewer", "finance")
    h = headers("v_switch")
    assert client.get("/finance/entries", headers=h).status_code == 200
    db = SessionLocal()
    user = db.query(models.User).filter_by(username="v_switch").one()
    user.permissions = "reviews"
    db.commit()
    db.close()
    assert client.get("/finance/entries", headers=h).status_code == 403
    assert client.get("/reviews/", headers=h).status_code == 200
