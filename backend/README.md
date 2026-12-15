# Eco Bel — Accounting & Inventory System (Backend)

FastAPI + SQLAlchemy backend covering: single-warehouse inventory tracking,
B2B wholesale sales with automatic per-customer discounts, free sample
distribution, finance entries (income/expense), and reports. Single user
role — anyone logged in has full access (per current project scope).

## Setup

```bash
python -m venv venv
source venv/bin/activate        # venv\Scripts\activate on Windows
pip install -r requirements.txt

cp .env.example .env            # then edit DATABASE_URL / SECRET_KEY
```

For local development without PostgreSQL installed, just leave
`DATABASE_URL` unset — it falls back to a local SQLite file automatically.
For production, point `DATABASE_URL` at your PostgreSQL instance.

Create the first user (you'll be prompted for the password; at least 10
characters). The schema must already exist (docs/DATABASE_SCHEMA_MANAGEMENT.md):

```bash
python create_admin.py admin                     # role "admin": every page
python create_admin.py sara --role orders        # role "orders": website orders only
python create_admin.py sara --role admin         # change an existing account's role
```

Optionally seed sample data (3 categories, 20 products, and ~18 months of
simulated B2B sales history) for demos/testing:

```bash
python seed_data.py
```

Run the server:

```bash
uvicorn app.main:app --reload
```

Interactive API docs: http://localhost:8000/docs

## Database schema — managed in Supabase

The shared database's schema is managed in Supabase with explicit, reviewed
SQL ([`../docs/DATABASE_SCHEMA_MANAGEMENT.md`](../docs/DATABASE_SCHEMA_MANAGEMENT.md)).
This service never creates, alters or migrates tables — not on startup and
not in `create_admin.py` / `seed_data.py`. On startup it only logs a warning
if the database lacks a table or column the models use.

- **Changing a model:** write the SQL change, update `app/models.py` here
  (and the website's mirror of the same table, if it maps it), review both,
  apply the SQL in Supabase — see the guide above.
- Tests build a throwaway SQLite database from the models (`tests/conftest.py`).
- `staff_users` is a legacy table no model uses; `alembic_version` is legacy
  metadata from the former Alembic migrations — both are left as they are.

## Sharing a database with ecobel-website

[ecobel-website](https://github.com/Mosapmohamd/ecobel-website) shares
this database — same `DATABASE_URL` in both `.env` files:

- **This service owns and manages**: `categories`, `products` (incl.
  `image_url`), `inventory_movements`, `finance_entries`, plus its own
  B2B/free-distribution tables — and now also admin actions on the
  website's tables (see below).
- **The website writes to, but doesn't manage**: `customers`, `coupons`,
  `orders`, `order_items`. It creates rows here at checkout/registration
  and validates coupons, but all *administration* of these — coupon
  CRUD, online-order status updates, sales analytics — lives in this
  service's API (`/coupons`, `/online-orders`, `/sales-analytics`) and
  its admin dashboard, not in the website.

Both services' `models.py` define the shared tables identically —
mirror any change on both sides.

**Local development**: point both services' `DATABASE_URL` at the same
database — a shared PostgreSQL/Supabase instance, or for quick local
testing, one shared SQLite file (absolute path, so it resolves the same
regardless of which repo's folder you run from):

```bash
# in both backend/.env files:
DATABASE_URL=sqlite:////absolute/path/to/a/shared/ecobel_shared_dev.db
```

Start this service first (or at the same time) — it creates/migrates the
schema; the website only warns in its log until the schema is ready.

## Project layout

```
app/
  main.py            FastAPI app, router wiring, CORS
  database.py         SQLAlchemy engine/session (Postgres or SQLite)
  models.py            ORM models — products, inventory movements, B2B
                        customers/orders, free distributions, finance
  schemas.py           Pydantic request/response models
  auth.py               JWT login + current-user dependency
  services.py           Shared stock-movement logic (keeps Product.quantity
                        in sync with InventoryMovement rows)
  routers/
    auth_router.py     POST /auth/login
    categories.py         /categories — dynamic product categories (list/create)
    products.py         /products — CRUD (rejects duplicate name+category)
    inventory.py         /inventory — manual restock/adjustment, movement log
    b2b.py                 /b2b/customers, /b2b/orders — automatic discount
                          calculation, stock deduction, auto finance entry
    free_distribution.py /free-distribution — sample tracking, stock deduction,
                          no revenue
    finance.py            /finance/entries — manual income/expense entries
    reports.py             /reports/dashboard, /reports/monthly-sales
```

## Key business rules encoded here

- **Inventory is append-only**: every stock change (restock, B2B sale, free
  distribution, manual adjustment) creates an `InventoryMovement` row.
  `Product.quantity` is a cache kept in sync by `services.apply_stock_movement`,
  so the movement log is always the audit trail of *why* stock changed.
- **B2B discount is never entered manually per order** — it's read from
  `B2BCustomer.discount_percentage` (fixed, pre-agreed) and applied
  automatically when an order is created.
- **A B2B order automatically creates a `FinanceEntry`** (category "مبيعات
  جملة B2B") — no separate manual bookkeeping step needed.
- **Free distribution has no revenue** — it only moves stock out and is
  visible in inventory reports, not sales reports.
- **Products are soft-deleted** (`is_active = False`), never hard-deleted,
  since past order items and movements reference them.
- **No two active products can share the same name within the same
  category** — enforced on both create and edit.

## Security notes

- **`SECRET_KEY` is required outside local SQLite dev** — if `DATABASE_URL`
  points at a real database and `SECRET_KEY` isn't set, the app refuses to
  start rather than silently signing tokens with a guessable default.
- **`/auth/login` is rate-limited** to 5 attempts/minute per IP (via
  `slowapi`) to slow down credential brute-forcing.
- **CORS is restricted** to `FRONTEND_ORIGINS` (comma-separated env var,
  defaults to the local Vite dev server only) instead of `*`.
- **Numeric inputs are bounds-checked** at the schema level: discounts are
  0–100%, prices/quantities/amounts can't be negative or zero where that
  wouldn't make sense (e.g. a finance entry amount, an order line quantity).
- **`create_admin.py` prompts for the password** instead of taking it as a
  plain CLI argument, so it doesn't end up in shell history or `ps` output.
- **List endpoints cap their page size** (`/inventory/movements` limit ≤
  500, `/reports/monthly-sales` months ≤ 36) to avoid unbounded queries.

## Online store admin (coupons, online orders, sales analytics)

```
GET    /coupons/                       list coupons
POST   /coupons/                       create — limit_type: duration | count | unlimited
PATCH  /coupons/{id}                   edit (can switch limit_type too)
POST   /coupons/{id}/renew             reset used_count to 0, reactivate
DELETE /coupons/{id}

GET    /online-orders/?status=...      website (b2c) orders
PATCH  /online-orders/{id}/status      pending -> shipped -> delivered / cancelled

GET    /sales-analytics/?source=all|online|b2b
       total_revenue, total_orders, orders_by_status, 30-day revenue
       series, top-5 products by quantity — online and B2B orders live in
       separate tables (orders vs b2b_orders) and stay that way; this
       endpoint only combines them in the response.

GET    /products/?status=active|archived|all
PATCH  /products/{id}                  edit name, category, price, short_description,
                                        description (plain text), is_active (restore)
DELETE /products/{id}                  archive (soft delete) — never a hard delete:
                                        orders, stock movements, B2B, offers,
                                        routines and reviews keep referring to it
POST   /products/{id}/image            upload/replace the main photo (jpg/png/webp, <=5MB)
DELETE /products/{id}/image            remove it (the first additional photo takes its place)
POST   /products/{id}/images           add a photo (main if there's none, else additional; max 8)
PUT    /products/{id}/images/order     {"image_ids": [...]} — order of the additional photos
PUT    /products/{id}/images/{img}     replace one additional photo's file
DELETE /products/{id}/images/{img}     remove one additional photo
POST   /products/{id}/images/{img}/primary   swap it with the main photo
                                        (photos live in Supabase Storage — app/product_images.py;
                                        a file is deleted only once no row refers to it)
```

## Not yet wired up (future work)

- Multi-warehouse support — intentionally out of scope; current schema
  assumes a single stock pool per the client's current operations.
