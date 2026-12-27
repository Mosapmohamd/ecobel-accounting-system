"""Staff roles: "admin" opens everything; "orders" opens website orders and
their returns only. The API enforces it, whatever the UI shows."""
import importlib
import pkgutil
import re

import pytest
from fastapi.testclient import TestClient

import create_admin
from app import auth, models, routers  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
ADMIN, ORDERS, PASSWORD = "roles_admin", "roles_orders", "Roles#Pass123"

# Routes an orders account may call; everything else must answer 403.
ORDERS_ALLOWED = re.compile(r"^/online-orders(/|$)")
# Routes that only need a signed-in account (or none).
NO_ROLE_NEEDED = {"/", "/auth/login", "/auth/me"}


@pytest.fixture(scope="module", autouse=True)
def staff():
    db = SessionLocal()
    for username, role in ((ADMIN, "admin"), (ORDERS, "orders")):
        if not db.query(models.User).filter_by(username=username).first():
            db.add(models.User(username=username, hashed_password=auth.hash_password(PASSWORD), role=role))
    db.commit()
    db.close()


def headers(username):
    return {"Authorization": f"Bearer {auth.create_access_token(data={'sub': username})}"}


def api_routes():
    """Every (method, path) the API serves, with path parameters filled in."""
    for path, ops in app.openapi()["paths"].items():
        concrete = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)
        for method in ops:
            yield method.upper(), path, concrete


ADMIN_ONLY_ROUTERS = {"integrations", "staff_accounts"}


def test_every_router_requires_a_role():
    """A new router that only checks sign-in would let an orders account in."""
    for info in pkgutil.iter_modules(routers.__path__):
        if info.name == "auth_router":
            continue
        router = importlib.import_module(f"app.routers.{info.name}").router
        calls = [d.dependency for d in router.dependencies]
        assert len(calls) == 1, f"app/routers/{info.name}.py must depend on exactly one role check"
        if info.name in ("online_orders", "order_returns"):
            assert calls == [auth.require_orders]
        elif info.name in ADMIN_ONLY_ROUTERS:
            assert calls == [auth.require_admin]
        else:
            # require_read("<this module's name>"): a viewer's pages are matched by that name.
            assert getattr(calls[0], "router", None) == info.name, f"app/routers/{info.name}.py: use auth.require_read('{info.name}')"


def test_orders_account_is_refused_everywhere_but_orders():
    h = headers(ORDERS)
    checked = 0
    for method, path, concrete in api_routes():
        if path in NO_ROLE_NEEDED or ORDERS_ALLOWED.match(path):
            continue
        r = client.request(method, concrete, headers=h, json={})
        assert r.status_code == 403, f"{method} {path} answered {r.status_code} to an orders account"
        checked += 1
    assert checked > 50  # the whole API, not a handful


def test_orders_account_can_work_on_orders():
    h = headers(ORDERS)
    assert client.get("/online-orders/", headers=h).status_code == 200
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/online-orders/{missing}/status-history", headers=h).status_code == 404
    assert client.get(f"/online-orders/{missing}/returns", headers=h).status_code == 404


def test_admin_account_opens_both():
    h = headers(ADMIN)
    assert client.get("/online-orders/", headers=h).status_code == 200
    assert client.get("/products/", headers=h).status_code == 200


def test_login_and_me_report_the_role():
    r = client.post("/auth/login", data={"username": ORDERS, "password": PASSWORD})
    assert r.status_code == 200 and r.json()["role"] == "orders"
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json() == {"username": ORDERS, "full_name": None, "role": "orders", "permissions": []}


def test_role_change_applies_to_an_existing_session():
    username = "roles_switch"
    create_admin.main([username, "Switch#Pass123", "--role", "orders"])
    h = headers(username)
    assert client.get("/products/", headers=h).status_code == 403
    create_admin.main([username, "--role", "admin"])
    assert client.get("/products/", headers=h).status_code == 200


def test_create_admin_defaults_to_admin_and_rejects_short_passwords(capsys):
    create_admin.main(["roles_new_admin", "Long#Enough1"])
    db = SessionLocal()
    assert db.query(models.User).filter_by(username="roles_new_admin").one().role == "admin"
    db.close()
    with pytest.raises(SystemExit):
        create_admin.main(["roles_short", "short#1"])
    assert "at least 10" in capsys.readouterr().err
