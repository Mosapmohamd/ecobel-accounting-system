import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Integer, Float, Date, DateTime, ForeignKey, Enum, Text, Boolean, UniqueConstraint,
    CheckConstraint, Index, JSON, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import backref, relationship

from .database import Base
from .product_images import public_url


def gen_id() -> str:
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Auth (single-role: every logged-in user has full access — per project scope)
# ---------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_id)
    username = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    # What the account may open: "admin" (الإدارة) — everything; "orders"
    # (مسؤول أوردرات) — website orders and their returns only; "viewer" (عرض
    # فقط) — READ-ONLY access to the pages listed in `permissions`. Enforced
    # by the API (app/auth.py), not only the UI.
    # docs/schema-changes/2026-12-15_staff_roles.sql, 2026-12-27_staff_permissions.sql
    role = Column(String(16), nullable=False, default="admin", server_default="admin")
    # Comma-separated section keys (auth.SECTION_READS) for a "viewer"; empty
    # for the other roles. Use `permission_list`.
    permissions = Column(Text, nullable=False, default="", server_default="")
    created_at = Column(DateTime(timezone=True), default=now)

    __table_args__ = (CheckConstraint("role IN ('admin', 'orders', 'viewer')", name="users_role_check"),)

    @property
    def permission_list(self) -> list:
        return [p for p in (self.permissions or "").split(",") if p]


# ---------------------------------------------------------------------------
# Products & Inventory
# ---------------------------------------------------------------------------
class Category(Base):
    """Dynamic product categories — the client can add new ones from the
    dashboard (originally fixed to skincare/haircare, opened up on request)."""
    __tablename__ = "categories"

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now)

    products = relationship("Product", back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)
    category_id = Column(String, ForeignKey("categories.id"), nullable=False)
    sku = Column(String, unique=True, nullable=True)
    sale_price = Column(Float, nullable=False, default=0)      # سعر البيع للمستهلك
    # "السعر قبل الخصم": shown struck through on the storefront next to the
    # price. Display only — orders, offers, reports and stock never read it;
    # they all use sale_price. Always above sale_price when set.
    compare_at_price = Column(Float, nullable=True)
    quantity = Column(Integer, nullable=False, default=0)      # الكمية الحالية بالمخزن
    low_stock_threshold = Column(Integer, nullable=False, default=10)
    is_active = Column(Boolean, default=True)
    # Storage key of the product photo ("products/<id>/<random>.<ext>") —
    # see app/product_images.py; `image_url` is the public URL built from it.
    image_key = Column(String, nullable=True)
    # One to three sentences next to the price on the product page.
    short_description = Column(Text, nullable=True)
    # The full description below the product's main details (plain text:
    # paragraphs, "## " headings and "- " bullet lines — never HTML).
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)

    category = relationship("Category", back_populates="products")
    # Additional photos, in display order; `image_key` stays the main photo.
    images = relationship(
        "ProductImage", back_populates="product", order_by="ProductImage.position",
        cascade="all, delete-orphan",
    )
    movements = relationship("InventoryMovement", back_populates="product")

    @property
    def stock_status(self) -> str:
        if self.quantity <= 0:
            return "out"
        if self.quantity <= self.low_stock_threshold:
            return "low"
        return "ok"

    @property
    def category_name(self) -> str:
        return self.category.name if self.category else ""

    @property
    def image_url(self) -> str | None:
        return public_url(self.image_key)


# Most additional photos one product may have (besides its main photo).
PRODUCT_IMAGES_MAX = 8


class ProductImage(Base):
    """An additional product photo (the main one is `Product.image_key`).
    Keys follow the same scheme as the main photo and are unique per upload."""
    __tablename__ = "product_images"
    __table_args__ = (Index("ix_product_images_product_position", "product_id", "position"),)

    id = Column(String, primary_key=True, default=gen_id)
    product_id = Column(String, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    image_key = Column(String, unique=True, nullable=False)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=now)

    product = relationship("Product", back_populates="images")

    @property
    def image_url(self) -> str | None:
        return public_url(self.image_key)


class MovementType(str, enum.Enum):
    restock = "restock"                    # وارد جديد للمخزون
    adjustment = "adjustment"               # تسوية يدوية (+/-)
    website_sale = "website_sale"           # بيع عادي (سيتكامل مع الموقع في مرحلة لاحقة)
    b2b_sale = "b2b_sale"                   # بيع جملة B2B
    free_distribution = "free_distribution"  # توزيع مجاني (عينات)
    customer_return = "customer_return"     # مرتجع عميل صالح للبيع (app/returns.py)


class InventoryMovement(Base):
    """Every change to stock quantity is logged here — the single source of truth
    for current stock (Product.quantity is a cached/denormalized value kept in
    sync by the service layer whenever a movement is created)."""
    __tablename__ = "inventory_movements"

    id = Column(String, primary_key=True, default=gen_id)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    type = Column(Enum(MovementType, native_enum=False), nullable=False)
    quantity_change = Column(Integer, nullable=False)  # negative = stock out, positive = stock in
    reference_id = Column(String, nullable=True)        # e.g. B2BOrder.id or FreeDistribution.id
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)

    product = relationship("Product", back_populates="movements")


# ---------------------------------------------------------------------------
# B2B (wholesale) customers & orders
# ---------------------------------------------------------------------------
class B2BCustomer(Base):
    __tablename__ = "b2b_customers"

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)               # e.g. "صيدلية النور"
    phone = Column(String, nullable=True)
    discount_percentage = Column(Float, nullable=False, default=0)  # fixed, pre-agreed
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)

    orders = relationship("B2BOrder", back_populates="customer")


class B2BOrder(Base):
    __tablename__ = "b2b_orders"

    id = Column(String, primary_key=True, default=gen_id)
    customer_id = Column(String, ForeignKey("b2b_customers.id"), nullable=False)
    total_amount = Column(Float, nullable=False, default=0)  # after customer's discount
    extra_discount_percentage = Column(Float, nullable=False, default=0)  # one-time, entered manually per order — on top of the customer's standing discount
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)

    customer = relationship("B2BCustomer", back_populates="orders")
    items = relationship("B2BOrderItem", back_populates="order", cascade="all, delete-orphan")


class B2BOrderItem(Base):
    __tablename__ = "b2b_order_items"

    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("b2b_orders.id"), nullable=False)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)          # product.sale_price at time of order
    discount_percentage = Column(Float, nullable=False)  # copied from customer at time of order
    line_total = Column(Float, nullable=False)           # unit_price * qty * (1 - discount)

    order = relationship("B2BOrder", back_populates="items")
    product = relationship("Product")


# ---------------------------------------------------------------------------
# Free distribution (samples to pharmacies / potential customers)
# ---------------------------------------------------------------------------
class RecipientType(str, enum.Enum):
    pharmacy = "pharmacy"                   # صيدلية
    potential_customer = "potential_customer"  # عميل محتمل


class FreeDistribution(Base):
    __tablename__ = "free_distributions"

    id = Column(String, primary_key=True, default=gen_id)
    recipient_name = Column(String, nullable=False)
    recipient_type = Column(Enum(RecipientType, native_enum=False), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)

    items = relationship("FreeDistributionItem", back_populates="distribution", cascade="all, delete-orphan")


class FreeDistributionItem(Base):
    __tablename__ = "free_distribution_items"

    id = Column(String, primary_key=True, default=gen_id)
    distribution_id = Column(String, ForeignKey("free_distributions.id"), nullable=False)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)

    distribution = relationship("FreeDistribution", back_populates="items")
    product = relationship("Product")


# ---------------------------------------------------------------------------
# Finance — expenses & income
# ---------------------------------------------------------------------------
class FinanceEntryType(str, enum.Enum):
    income = "income"
    expense = "expense"


class FinanceEntry(Base):
    __tablename__ = "finance_entries"

    id = Column(String, primary_key=True, default=gen_id)
    type = Column(Enum(FinanceEntryType, native_enum=False), nullable=False)
    category = Column(String, nullable=False)   # e.g. "مبيعات الموقع", "مواد خام", "شحن", "أخرى"
    amount = Column(Float, nullable=False)
    description = Column(Text, nullable=True)
    reference_id = Column(String, nullable=True)  # links to a B2BOrder id, website Order id, etc.
    source = Column(String, nullable=True)  # "website" | "b2b" | "spending" — NULL (old rows) is treated as "spending"
    entry_date = Column(DateTime(timezone=True), default=now)
    created_at = Column(DateTime(timezone=True), default=now)


# ===========================================================================
# WEBSITE-SHARED TABLES — mirrored exactly from ecobel-website's models.
# Both services read/write these same rows. Keep byte-for-byte in sync.
# Online (b2c) orders originate on the website; the admin manages them here.
# ===========================================================================

class Customer(Base):
    """Two kinds of row that are never merged: an account (has a password,
    signs in, owns the orders it places while signed in) and a guest
    profile (no password; groups the guest orders placed with one phone).
    A phone number alone never proves ownership, so guest checkout never
    touches an account and registering never takes over a guest profile.
    At most one account and one guest profile per phone."""
    __tablename__ = "customers"
    __table_args__ = (
        Index("uq_customers_account_phone", "phone", unique=True,
              postgresql_where=text("hashed_password IS NOT NULL"), sqlite_where=text("hashed_password IS NOT NULL")),
        Index("uq_customers_guest_phone", "phone", unique=True,
              postgresql_where=text("hashed_password IS NULL"), sqlite_where=text("hashed_password IS NULL")),
    )

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=False, index=True)
    email = Column(String, nullable=True)
    address = Column(Text, nullable=True)
    hashed_password = Column(String, nullable=True)  # NULL = guest profile
    created_at = Column(DateTime(timezone=True), default=now)

    orders = relationship("Order", back_populates="customer")


class CouponDiscountType(str, enum.Enum):
    percentage = "percentage"
    fixed = "fixed"


class Coupon(Base):
    __tablename__ = "coupons"

    id = Column(String, primary_key=True, default=gen_id)
    code = Column(String, unique=True, nullable=False, index=True)
    discount_type = Column(Enum(CouponDiscountType, native_enum=False), nullable=False)
    discount_value = Column(Float, nullable=False)
    min_order_amount = Column(Float, nullable=False, default=0)
    max_uses = Column(Integer, nullable=True)
    used_count = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, default=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)


class OrderStatus(str, enum.Enum):
    pending = "pending"        # قيد التجهيز
    shipped = "shipped"        # في الطريق
    delivered = "delivered"    # تم التوصيل
    cancelled = "cancelled"    # ملغي


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=gen_id)
    order_number = Column(String, unique=True, nullable=False, index=True)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=True)

    customer_name = Column(String, nullable=False)
    customer_phone = Column(String, nullable=False)
    city = Column(String, nullable=True)
    shipping_address = Column(Text, nullable=False)

    status = Column(Enum(OrderStatus, native_enum=False), nullable=False, default=OrderStatus.pending)
    payment_method = Column(String, nullable=False, default="cash_on_delivery")

    subtotal = Column(Float, nullable=False, default=0)
    coupon_id = Column(String, ForeignKey("coupons.id"), nullable=True)
    discount_amount = Column(Float, nullable=False, default=0)  # coupon discount
    # Product discount from promotions (app/promotions.py); the shipping
    # discount is recorded per offer in order_promotions.
    promotion_discount = Column(Float, nullable=False, default=0)
    shipping_fee = Column(Float, nullable=False, default=0)
    total_amount = Column(Float, nullable=False, default=0)

    note = Column(Text, nullable=True)
    # HMAC of a guest checkout's IP address (ecobel-website app/abuse_limits.py)
    # for the per-IP guest order limit — never the raw address. NULL for
    # signed-in customers' orders.
    client_ip_hash = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)

    customer = relationship("Customer", back_populates="orders")
    coupon = relationship("Coupon")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderStatusChange(Base):
    """Audit trail of staff status changes on a website order (who, when,
    from → to, and what it did to revenue and stock). Append-only."""
    __tablename__ = "order_status_changes"

    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False, index=True)
    from_status = Column(String, nullable=False)
    to_status = Column(String, nullable=False)
    changed_by = Column(String, nullable=False)          # staff username
    revenue_change = Column(Float, nullable=False, default=0)   # + recognized / − reversed
    units_restored = Column(Integer, nullable=False, default=0)  # stock given back
    created_at = Column(DateTime(timezone=True), default=now)


class OrderReturn(Base):
    """A customer return recorded by staff against a delivered website order
    (app/returns.py): which units came back, why, when, who processed it,
    and what it reversed. Append-only."""
    __tablename__ = "order_returns"

    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False, index=True)
    # Client-generated per submission: a retried request finds this row
    # instead of recording the return twice.
    request_id = Column(String(64), nullable=False, unique=True)
    reason = Column(String(200), nullable=False)
    note = Column(Text, nullable=True)
    returned_on = Column(Date, nullable=False)          # when the goods came back
    processed_by = Column(String, nullable=False)       # staff username
    merchandise_value = Column(Float, nullable=False, default=0)  # value of the returned units
    revenue_reversed = Column(Float, nullable=False, default=0)   # what the ledger reversed (0 if never recognized)
    created_at = Column(DateTime(timezone=True), default=now)

    items = relationship("OrderReturnItem", back_populates="order_return", cascade="all, delete-orphan")


class OrderReturnItem(Base):
    __tablename__ = "order_return_items"

    id = Column(String, primary_key=True, default=gen_id)
    return_id = Column(String, ForeignKey("order_returns.id", ondelete="CASCADE"), nullable=False, index=True)
    order_item_id = Column(String, ForeignKey("order_items.id"), nullable=False, index=True)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)          # units returned
    restock = Column(Boolean, nullable=False)           # sellable → put back in stock
    amount = Column(Float, nullable=False, default=0)   # value of these units

    order_return = relationship("OrderReturn", back_populates="items")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    product_name = Column(String, nullable=False)
    unit_price = Column(Float, nullable=False)
    quantity = Column(Integer, nullable=False)
    line_total = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")


# ===========================================================================
# WEBSITE MERCHANDISING — offers (single-product discounts shown on the
# homepage) and routines (curated 2-3 product bundles). Owned and managed
# here; the website only reads these to render its homepage sections and
# to price them correctly at checkout.
# ===========================================================================

class Offer(Base):
    __tablename__ = "offers"

    id = Column(String, primary_key=True, default=gen_id)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    title = Column(String, nullable=False)          # e.g. "خصم الصيف"
    offer_price = Column(Float, nullable=False)      # the discounted price, shown alongside the original
    is_active = Column(Boolean, default=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)

    product = relationship("Product")

    @property
    def product_name(self) -> str:
        return self.product.name if self.product else ""

    @property
    def original_price(self) -> float:
        return self.product.sale_price if self.product else 0

    @property
    def image_url(self) -> str | None:
        return self.product.image_url if self.product else None


class Routine(Base):
    __tablename__ = "routines"

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)            # e.g. "روتين العناية الصباحي"
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=now)

    items = relationship("RoutineItem", back_populates="routine", cascade="all, delete-orphan", order_by="RoutineItem.position")


class RoutineItem(Base):
    __tablename__ = "routine_items"

    id = Column(String, primary_key=True, default=gen_id)
    routine_id = Column(String, ForeignKey("routines.id"), nullable=False)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    position = Column(Integer, nullable=False, default=0)

    routine = relationship("Routine", back_populates="items")
    product = relationship("Product")

    @property
    def product_name(self) -> str:
        return self.product.name if self.product else ""

    @property
    def sale_price(self) -> float:
        return self.product.sale_price if self.product else 0

    @property
    def image_url(self) -> str | None:
        return self.product.image_url if self.product else None


class ShippingRate(Base):
    """City -> delivery fee, set by the admin. Looked up at checkout on the
    website; a city with no row here falls back to a default fee there."""
    __tablename__ = "shipping_rates"

    id = Column(String, primary_key=True, default=gen_id)
    city = Column(String, unique=True, nullable=False)
    fee = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=now)


class Review(Base):
    """Mirrored from ecobel-website, which creates these (verified purchase
    required). This system owns moderation — a review stays hidden from
    the public until is_approved is set true here."""
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("customer_id", "product_id", name="uq_review_customer_product"),)

    id = Column(String, primary_key=True, default=gen_id)
    product_id = Column(String, ForeignKey("products.id"), nullable=False)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    rating = Column(Integer, nullable=False)  # 1-5
    comment = Column(Text, nullable=True)
    is_approved = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=now)

    product = relationship("Product")
    customer = relationship("Customer")

    @property
    def customer_name(self) -> str:
        return self.customer.name if self.customer else ""

    @property
    def product_name(self) -> str:
        return self.product.name if self.product else ""


# ===========================================================================
# HOMEPAGE MERCHANDISING — owned and managed by ecobel-accounting-system
# (المتجر الإلكتروني ← واجهة المتجر); the website only reads these.
# One row per homepage slot: `position` is the display order (1 = first),
# and a product/routine can hold at most one slot. The CHECK constraints
# cap the homepage at 8 featured products and 2 featured routines.
# ===========================================================================

FEATURED_PRODUCTS_MAX = 8
FEATURED_ROUTINES_MAX = 2


class FeaturedProduct(Base):
    __tablename__ = "featured_products"
    __table_args__ = (
        CheckConstraint(f"position BETWEEN 1 AND {FEATURED_PRODUCTS_MAX}", name="ck_featured_products_position"),
    )

    position = Column(Integer, primary_key=True, autoincrement=False)
    product_id = Column(String, ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now)

    product = relationship("Product")


class FeaturedRoutine(Base):
    __tablename__ = "featured_routines"
    __table_args__ = (
        CheckConstraint(f"position BETWEEN 1 AND {FEATURED_ROUTINES_MAX}", name="ck_featured_routines_position"),
    )

    position = Column(Integer, primary_key=True, autoincrement=False)
    routine_id = Column(String, ForeignKey("routines.id", ondelete="CASCADE"), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=now)

    routine = relationship("Routine")


class AuthThrottle(Base):
    """Failed sign-ins per account identifier, shared by every server
    process (customer sign-in on the storefront, staff sign-in here).
    `key` is an HMAC of "<namespace>:<identifier>" — phone numbers and
    usernames are never stored in clear. Entries expire by time."""
    __tablename__ = "auth_throttle"

    key = Column(String(64), primary_key=True)
    failures = Column(Integer, nullable=False, default=0)
    window_started_at = Column(DateTime(timezone=True), nullable=False, default=now)
    blocked_until = Column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# Promotions — the admin Offer Builder's cart-level offers (app/promotions.py
# holds the rules). Schema: docs/schema-changes/2026-10-24_promotions.sql.
# ---------------------------------------------------------------------------
PROMOTION_TYPES = ("bundle", "free_shipping", "percentage", "fixed_amount", "buy_x_get_y")
PROMOTION_STATUSES = ("draft", "active", "inactive")  # "scheduled"/"expired" are derived from the dates

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Promotion(Base):
    __tablename__ = "promotions"
    __table_args__ = (
        CheckConstraint("starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at", name="ck_promotions_dates"),
    )

    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    badge_text = Column(String, nullable=True)
    type = Column(String, nullable=False)
    status = Column(String, nullable=False, default="draft")
    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    priority = Column(Integer, nullable=False, default=0)
    combinable = Column(Boolean, nullable=False, default=False)
    min_subtotal = Column(Float, nullable=True)
    usage_limit = Column(Integer, nullable=True)
    per_customer_limit = Column(Integer, nullable=True)
    used_count = Column(Integer, nullable=False, default=0)
    config = Column(JSONType, nullable=False, default=dict)
    created_by = Column(String, nullable=True)
    updated_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)

    targets = relationship("PromotionTarget", back_populates="promotion", cascade="all, delete-orphan")


class PromotionTarget(Base):
    """A product or a category an offer applies to ('eligible') or gives
    away ('reward', Buy X Get Y). Exactly one of product_id / category_id."""
    __tablename__ = "promotion_targets"
    __table_args__ = (
        CheckConstraint("(product_id IS NULL) <> (category_id IS NULL)", name="ck_promotion_targets_one_target"),
        CheckConstraint("quantity BETWEEN 1 AND 50", name="ck_promotion_targets_quantity"),
        Index("ix_promotion_targets_promotion", "promotion_id"),
    )

    id = Column(String, primary_key=True, default=gen_id)
    promotion_id = Column(String, ForeignKey("promotions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)
    product_id = Column(String, ForeignKey("products.id"), nullable=True)
    category_id = Column(String, ForeignKey("categories.id"), nullable=True)
    # Units of this product in a FIXED bundle (config.mode "combination");
    # 1 everywhere else. Schema: docs/schema-changes/2026-10-26_*.sql.
    quantity = Column(Integer, nullable=False, default=1, server_default=text("1"))

    promotion = relationship("Promotion", back_populates="targets")


class OrderPromotion(Base):
    """What one order received from one offer — with a snapshot of the
    offer's terms at purchase time, so the order stays explainable after the
    offer changes. promotion_id is intentionally not a foreign key."""
    __tablename__ = "order_promotions"
    __table_args__ = (
        Index("ix_order_promotions_order", "order_id"),
        Index("ix_order_promotions_promotion_customer", "promotion_id", "customer_id"),
    )

    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    promotion_id = Column(String, nullable=False)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)
    terms = Column(JSONType, nullable=False, default=dict)
    discount = Column(Float, nullable=False, default=0)
    shipping_discount = Column(Float, nullable=False, default=0)
    details = Column(JSONType, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=now)

    order = relationship("Order", backref=backref("applied_promotions", order_by="OrderPromotion.created_at"))


class StorefrontSetting(Base):
    """Runtime storefront settings, one validated JSON value per key (e.g.
    "announcement_bar") — read by the storefront without a rebuild, edited
    in the accounting system. Never HTML or CSS: structured fields only."""
    __tablename__ = "storefront_settings"

    key = Column(String, primary_key=True)
    value = Column(JSONType, nullable=False, default=dict)
    updated_by = Column(String, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)
