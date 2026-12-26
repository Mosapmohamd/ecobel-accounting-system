"""Product "السعر قبل الخصم" (compare_at_price): display-only, always above the
real price, never read by offers, orders or reports. Throwaway SQLite DB."""
import pytest
from fastapi.testclient import TestClient

from app import auth, models
from app.database import SessionLocal
from app.main import app

client = TestClient(app)
H = {"Authorization": f"Bearer {auth.create_access_token({'sub': 'cmp_staff'})}"}
CAT = "اختبار السعر قبل الخصم"


@pytest.fixture(scope="module", autouse=True)
def seed():
    db = SessionLocal()
    db.add(models.User(username="cmp_staff", hashed_password=auth.hash_password("x")))
    db.add(models.Category(name=CAT))
    db.commit()
    yield db.query(models.Category).filter_by(name=CAT).one().id
    db.close()


@pytest.fixture()
def cat_id(seed):
    return seed


def make(cat_id, name, **kw):
    r = client.post("/products/", json={"name": name, "category_id": cat_id, "sale_price": 150, **kw}, headers=H)
    return r


def test_create_with_compare_at_and_read_back(cat_id):
    r = make(cat_id, "منتج قبل الخصم 1", compare_at_price=300)
    assert r.status_code == 201, r.text
    assert r.json()["sale_price"] == 150 and r.json()["compare_at_price"] == 300
    assert client.get(f"/products/{r.json()['id']}", headers=H).json()["compare_at_price"] == 300


def test_it_is_optional(cat_id):
    r = make(cat_id, "منتج قبل الخصم 2")
    assert r.status_code == 201 and r.json()["compare_at_price"] is None


@pytest.mark.parametrize("value", [150, 100, 0, -5])
def test_create_rejects_a_value_that_is_not_above_the_price(cat_id, value):
    assert make(cat_id, f"منتج مرفوض {value}", compare_at_price=value).status_code == 422


def test_update_sets_changes_and_clears_it(cat_id):
    pid = make(cat_id, "منتج قبل الخصم 3").json()["id"]
    assert client.patch(f"/products/{pid}", json={"compare_at_price": 300}, headers=H).json()["compare_at_price"] == 300
    assert client.patch(f"/products/{pid}", json={"compare_at_price": 250}, headers=H).json()["compare_at_price"] == 250
    r = client.patch(f"/products/{pid}", json={"compare_at_price": None}, headers=H)
    assert r.status_code == 200 and r.json()["compare_at_price"] is None


def test_update_refuses_a_value_that_is_not_above_the_price(cat_id):
    pid = make(cat_id, "منتج قبل الخصم 4", compare_at_price=300).json()["id"]
    assert client.patch(f"/products/{pid}", json={"compare_at_price": 150}, headers=H).status_code == 400
    # raising the price to or past the old price is refused too, and nothing changes
    assert client.patch(f"/products/{pid}", json={"sale_price": 300}, headers=H).status_code == 400
    assert client.patch(f"/products/{pid}", json={"sale_price": 400}, headers=H).status_code == 400
    got = client.get(f"/products/{pid}", headers=H).json()
    assert (got["sale_price"], got["compare_at_price"]) == (150, 300)
    # both together are checked together
    r = client.patch(f"/products/{pid}", json={"sale_price": 400, "compare_at_price": 500}, headers=H)
    assert r.status_code == 200 and (r.json()["sale_price"], r.json()["compare_at_price"]) == (400, 500)


def test_other_edits_are_not_blocked_and_offers_still_use_the_real_price(cat_id):
    pid = make(cat_id, "منتج قبل الخصم 5", compare_at_price=300).json()["id"]
    assert client.patch(f"/products/{pid}", json={"short_description": "وصف"}, headers=H).status_code == 200
    # an offer is checked against sale_price (150), not the price before the discount (300)
    assert client.post("/offers/", json={"product_id": pid, "title": "خصم", "offer_price": 200}, headers=H).status_code == 400
    ok = client.post("/offers/", json={"product_id": pid, "title": "خصم 20%", "offer_price": 120}, headers=H)
    assert ok.status_code == 201 and ok.json()["original_price"] == 150
