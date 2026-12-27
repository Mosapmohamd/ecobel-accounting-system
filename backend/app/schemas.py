import re
from datetime import date, datetime, timedelta
from enum import Enum as PyEnum
from typing import Optional, List, Literal
from pydantic import AliasPath, BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from . import cairo_time
from .models import MovementType, RecipientType, FinanceEntryType, CouponDiscountType, OrderStatus


# ---------------- Shared input checks ----------------
def _not_null(v):
    """PATCH bodies: leaving a field out keeps its value; sending null for a
    field that can't be empty is an error (422) instead of a database error
    or a stored NULL that later reads fail on."""
    if v is None:
        raise ValueError("الحقل ده مطلوب ومينفعش يبقى فاضي")
    return v


def _required_text(message: str, max_length: int = 200):
    """Trimmed text that can't be blank (None passes — required-ness is the
    field's own business)."""
    def check(v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError(message)
        if len(v) > max_length:
            raise ValueError(f"الحد الأقصى {max_length} حرف")
        return v
    return check


def _distinct_products(v: Optional[List[str]]) -> Optional[List[str]]:
    if v is not None and len(set(v)) != len(v):
        raise ValueError("نفس المنتج متكرر — كل منتج مرة واحدة")
    return v


# ---------------- Categories ----------------
CATEGORY_NAME_MAX = 100


def _category_name(v: Optional[str]) -> Optional[str]:
    """Trimmed, inner spaces collapsed, not blank, at most 100 characters."""
    if v is None:
        return v
    v = " ".join(v.split())
    if not v:
        raise ValueError("اسم الفئة مطلوب")
    if len(v) > CATEGORY_NAME_MAX:
        raise ValueError(f"اسم الفئة طويل — الحد الأقصى {CATEGORY_NAME_MAX} حرف")
    return v


class CategoryCreate(BaseModel):
    name: str

    _name = field_validator("name")(classmethod(lambda cls, v: _category_name(v)))


class CategoryUpdate(BaseModel):
    name: str

    _name = field_validator("name")(classmethod(lambda cls, v: _category_name(v)))


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    created_at: datetime
    # Products in the category: shown on the storefront (active) and archived.
    # Filled by the categories endpoints; other endpoints leave them at 0.
    product_count: int = 0
    archived_product_count: int = 0


# ---------------- Auth ----------------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    # So the UI can show only what the account may open; the API enforces it.
    role: Optional[str] = None
    # The pages a "viewer" may read (empty for the other roles).
    permissions: List[str] = []


class StaffMe(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    username: str
    full_name: Optional[str] = None
    role: str
    permissions: List[str] = Field(default=[], validation_alias="permission_list")


class UserCreate(BaseModel):
    username: str
    password: str
    full_name: Optional[str] = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    full_name: Optional[str] = None


# ---------------- Staff accounts (Settings → Staff) ----------------
STAFF_PASSWORD_MIN = 10  # same floor as create_admin.py
_STAFF_USERNAME = re.compile(r"^[a-z0-9._-]{3,32}$")


def _staff_password(v: str) -> str:
    if len(v) < STAFF_PASSWORD_MIN:
        raise ValueError(f"كلمة المرور لازم تكون {STAFF_PASSWORD_MIN} حروف أو أرقام على الأقل")
    if len(v.encode("utf-8")) > 72:
        # bcrypt reads only the first 72 bytes: refuse rather than silently cut.
        raise ValueError("كلمة المرور طويلة جدًا (الحد الأقصى 72 حرف)")
    return v


def _sections(v):
    """Page keys a viewer may read: known keys only, no repeats, order kept."""
    from . import auth  # not at import time: auth imports models

    if v is None:
        return v
    unknown = [k for k in v if k not in auth.SECTIONS]
    if unknown:
        raise ValueError("صفحة غير معروفة في الصلاحيات")
    return list(dict.fromkeys(v))


StaffRoleName = Literal["admin", "orders", "viewer"]


class StaffAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    full_name: Optional[str] = None
    role: StaffRoleName
    permissions: List[str] = Field(default=[], validation_alias="permission_list")
    created_at: Optional[datetime] = None


class StaffAccountCreate(BaseModel):
    username: str
    password: str
    full_name: Optional[str] = None
    role: StaffRoleName = "orders"
    permissions: List[str] = []

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        v = v.strip()
        if not _STAFF_USERNAME.match(v):
            raise ValueError("اسم المستخدم 3 إلى 32 حرف إنجليزي صغير أو أرقام أو . _ - بدون مسافات")
        return v

    _password = field_validator("password")(classmethod(lambda cls, v: _staff_password(v)))
    _full_name = field_validator("full_name")(classmethod(lambda cls, v: (v.strip() or None) if v else None))
    _permissions = field_validator("permissions")(classmethod(lambda cls, v: _sections(v)))

    @model_validator(mode="after")
    def _viewer_needs_pages(self):
        if self.role == "viewer" and not self.permissions:
            raise ValueError("اختار صفحة واحدة على الأقل للحساب ده")
        if self.role != "viewer":
            self.permissions = []  # only a viewer's pages mean anything
        return self


class StaffAccountUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[StaffRoleName] = None
    permissions: Optional[List[str]] = None

    _role = field_validator("role", mode="before")(classmethod(lambda cls, v: _not_null(v)))
    _permissions = field_validator("permissions", mode="before")(classmethod(lambda cls, v: _not_null(v)))
    _permissions_known = field_validator("permissions")(classmethod(lambda cls, v: _sections(v)))
    _full_name = field_validator("full_name")(classmethod(lambda cls, v: (v.strip() or None) if v else None))


class StaffPasswordReset(BaseModel):
    password: str

    _password = field_validator("password")(classmethod(lambda cls, v: _staff_password(v)))


# ---------------- Products ----------------
SHORT_DESCRIPTION_MAX = 400
DESCRIPTION_MAX = 8000


def _clean_name(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    v = v.strip()
    if not v:
        raise ValueError("اسم المنتج مطلوب")
    if len(v) > 200:
        raise ValueError("اسم المنتج طويل جدًا")
    return v


def _clean_text(v: Optional[str]) -> Optional[str]:
    """Descriptions are plain text: trimmed, Windows line endings normalized,
    and empty means "no description" (NULL), not an empty string."""
    if v is None:
        return None
    v = "\n".join(line.rstrip() for line in v.splitlines()).strip()
    return v or None


COMPARE_AT_MESSAGE = "السعر قبل الخصم لازم يكون أكبر من سعر البيع"


class ProductCreate(BaseModel):
    name: str
    category_id: str
    sku: Optional[str] = None
    sale_price: float = Field(0, ge=0)
    compare_at_price: Optional[float] = Field(None, gt=0)  # "السعر قبل الخصم", display only
    quantity: int = Field(0, ge=0)
    low_stock_threshold: int = Field(10, ge=0)
    short_description: Optional[str] = Field(None, max_length=SHORT_DESCRIPTION_MAX)
    description: Optional[str] = Field(None, max_length=DESCRIPTION_MAX)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))
    _texts = field_validator("short_description", "description")(classmethod(lambda cls, v: _clean_text(v)))

    @model_validator(mode="after")
    def _compare_at_above_price(self):
        if self.compare_at_price is not None and self.compare_at_price <= self.sale_price:
            raise ValueError(COMPARE_AT_MESSAGE)
        return self


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[str] = None
    sku: Optional[str] = None
    sale_price: Optional[float] = Field(None, ge=0)
    compare_at_price: Optional[float] = Field(None, gt=0)  # null clears it
    low_stock_threshold: Optional[int] = Field(None, ge=0)
    is_active: Optional[bool] = None
    short_description: Optional[str] = Field(None, max_length=SHORT_DESCRIPTION_MAX)
    description: Optional[str] = Field(None, max_length=DESCRIPTION_MAX)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))
    _texts = field_validator("short_description", "description")(classmethod(lambda cls, v: _clean_text(v)))

    # Leaving a field out keeps its value; sending null for one of these is
    # an error (422) — they can't be empty, and is_active null would store a
    # product every later read fails on. sku and the descriptions may be null.
    @field_validator("name", "category_id", "sale_price", "low_stock_threshold", "is_active", mode="before")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("الحقل ده مطلوب ومينفعش يبقى فاضي")
        return v


class ProductPhotoOut(BaseModel):
    """An additional product photo (the main one is `ProductOut.image_url`)."""
    model_config = ConfigDict(from_attributes=True)
    id: str
    image_url: Optional[str] = None
    position: int


class ProductImagesOrder(BaseModel):
    """Every additional photo id of the product, in the new display order."""
    image_ids: List[str] = Field(..., max_length=50)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    category_id: str
    category_name: str
    sku: Optional[str]
    sale_price: float
    compare_at_price: Optional[float] = None
    quantity: int
    low_stock_threshold: int
    is_active: bool
    stock_status: str
    image_url: Optional[str] = None
    images: List[ProductPhotoOut] = []
    short_description: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime


# ---------------- Inventory movements ----------------
class StockAdjustment(BaseModel):
    product_id: str
    quantity_change: int = Field(..., description="Positive to add stock, negative to remove")
    note: Optional[str] = None


class InventoryMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_id: str
    type: MovementType
    quantity_change: int
    reference_id: Optional[str]
    note: Optional[str]
    created_at: datetime


# ---------------- B2B ----------------
class B2BCustomerCreate(BaseModel):
    # Same limits as editing (B2BCustomerUpdate).
    name: str
    phone: Optional[str] = Field(None, max_length=40)
    discount_percentage: float = Field(0, ge=0, le=100)
    notes: Optional[str] = Field(None, max_length=2000)

    _name = field_validator("name")(classmethod(lambda cls, v: _required_text("اسم العميل مطلوب")(v)))


class B2BCustomerUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    discount_percentage: Optional[float] = Field(None, ge=0, le=100)
    notes: Optional[str] = Field(None, max_length=2000)

    # Leaving a field out keeps it; name and discount can't be emptied
    # (phone and notes can be cleared with null).
    @field_validator("name", "discount_percentage", mode="before")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("الحقل ده مطلوب ومينفعش يبقى فاضي")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("اسم العميل مطلوب")
        return v

    @field_validator("phone", "notes")
    @classmethod
    def _blank_is_none(cls, v: Optional[str]) -> Optional[str]:
        return (v.strip() or None) if v is not None else None


class B2BCustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    phone: Optional[str]
    discount_percentage: float
    notes: Optional[str]
    created_at: datetime


class B2BOrderItemIn(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0)


class B2BOrderCreate(BaseModel):
    customer_id: str
    items: List[B2BOrderItemIn]
    note: Optional[str] = None
    extra_discount_percentage: float = Field(0, ge=0, le=100, description="One-time extra discount for this order only — entered manually, on top of the customer's standing discount")


class B2BOrderUpdate(BaseModel):
    """The editable part of an order: its products and quantities, note and
    one-time extra discount (the customer can't change)."""
    items: List[B2BOrderItemIn] = Field(..., min_length=1, max_length=100)
    note: Optional[str] = Field(None, max_length=2000)
    extra_discount_percentage: float = Field(0, ge=0, le=100)


class B2BOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    product_name: Optional[str] = Field(None, validation_alias=AliasPath("product", "name"))
    quantity: int
    unit_price: float
    discount_percentage: float
    line_total: float


class B2BOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    customer_id: str
    # The customer's name, so a list of orders needs no customer lookup.
    customer_name: Optional[str] = Field(None, validation_alias=AliasPath("customer", "name"))
    total_amount: float
    extra_discount_percentage: float
    note: Optional[str]
    created_at: datetime
    items: List[B2BOrderItemOut]


# ---------------- Free distribution ----------------
class FreeDistributionItemIn(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0)


class FreeDistributionCreate(BaseModel):
    recipient_name: str
    recipient_type: RecipientType
    items: List[FreeDistributionItemIn]
    note: Optional[str] = None

    _recipient = field_validator("recipient_name")(classmethod(lambda cls, v: _required_text("اسم المستلم مطلوب")(v)))


class FreeDistributionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    quantity: int


class FreeDistributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    recipient_name: str
    recipient_type: RecipientType
    note: Optional[str]
    created_at: datetime
    items: List[FreeDistributionItemOut]


# ---------------- Finance ----------------
class FinanceEntryCreate(BaseModel):
    """A manual entry — income or expense, under any section (website, B2B
    or general spending). It never counts as sales revenue: revenue and B2B
    sales come only from the automatic entries of orders (app/revenue.py);
    manual income is "other income", manual expenses operating expenses."""
    type: FinanceEntryType
    category: str
    amount: float = Field(..., gt=0)
    description: Optional[str] = Field(None, max_length=500)
    entry_date: Optional[datetime] = None
    source: Literal["website", "b2b", "spending"] = "spending"

    _category = field_validator("category")(classmethod(lambda cls, v: _required_text("الفئة مطلوبة", 100)(" ".join(v.split()))))


class FinanceEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    type: FinanceEntryType
    category: str
    amount: float
    description: Optional[str]
    reference_id: Optional[str]
    source: Optional[str] = None
    entry_date: datetime

    @computed_field
    @property
    def is_manual(self) -> bool:
        """Entered by staff. Automatic entries (orders, edits, cancellations,
        returns) always point at their order; manual ones never do."""
        return self.reference_id is None


# ---------------- Reports ----------------
class DashboardSummary(BaseModel):
    period: str                       # echoes back the requested period
    total_products: int
    low_stock_count: int
    out_of_stock_count: int
    # Sales revenue = completed AND paid orders (app/revenue.py).
    period_revenue: float = 0
    period_online_revenue: float = 0
    period_returns: float = 0          # revenue reversed by customer returns (already netted out of period_revenue)
    period_b2b_sales: float           # B2B part of period_revenue
    period_other_income: float = 0    # manual income entries (not sales)
    period_income: float              # period_revenue + period_other_income
    period_expense: float             # operating expenses (revenue reversals excluded)
    free_distribution_events: int     # number of distribution records in the period
    free_distribution_pieces: int     # total units given away as samples in the period


class MonthlySalesPoint(BaseModel):
    month: str
    total: float


# ---------------- Online store: product image ----------------
class ProductImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    image_url: Optional[str] = None


# ---------------- Online store: coupons ----------------
class CouponLimitType(str, PyEnum):
    duration = "duration"
    count = "count"
    unlimited = "unlimited"


class CouponCreate(BaseModel):
    code: str
    discount_type: CouponDiscountType
    discount_value: float = Field(..., gt=0)
    min_order_amount: float = Field(0, ge=0)
    limit_type: CouponLimitType = CouponLimitType.unlimited
    max_uses: Optional[int] = Field(None, gt=0)
    expires_at: Optional[datetime] = None


class CouponUpdate(BaseModel):
    discount_value: Optional[float] = Field(None, gt=0)
    min_order_amount: Optional[float] = Field(None, ge=0)
    limit_type: Optional[CouponLimitType] = None
    max_uses: Optional[int] = Field(None, gt=0)
    expires_at: Optional[datetime] = None
    is_active: Optional[bool] = None

    # max_uses / expires_at may be cleared with null; these can't.
    _required = field_validator("discount_value", "min_order_amount", "is_active", mode="before")(classmethod(lambda cls, v: _not_null(v)))


class CouponOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    code: str
    discount_type: CouponDiscountType
    discount_value: float
    min_order_amount: float
    max_uses: Optional[int]
    used_count: int
    is_active: bool
    expires_at: Optional[datetime]
    created_at: datetime


# ---------------- Online store: orders ----------------
class OnlineOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


# The order lifecycle. Cancelling releases stock and reverses revenue, so a
# cancelled order can't be revived (that would sell stock it no longer
# holds); delivered is final too.
# Where staff can move a website order (the admin status dropdown). Steps
# can be skipped (pending → delivered); a shipment can go back to pending;
# a delivered order can only be cancelled (its revenue is reversed and its
# stock given back — app/order_ledger.py); a cancelled order is final (its
# stock and coupon were released, so reviving it could oversell).
ORDER_TRANSITIONS: dict[OrderStatus, List[OrderStatus]] = {
    OrderStatus.pending: [OrderStatus.shipped, OrderStatus.delivered, OrderStatus.cancelled],
    OrderStatus.shipped: [OrderStatus.pending, OrderStatus.delivered, OrderStatus.cancelled],
    OrderStatus.delivered: [OrderStatus.cancelled],
    OrderStatus.cancelled: [],
}


class OrderPromotionOut(BaseModel):
    """What an online order got from one cart offer (snapshot at checkout)."""
    model_config = ConfigDict(from_attributes=True)
    promotion_id: str
    name: str
    type: str
    discount: float
    shipping_discount: float
    details: dict = {}


class OnlineOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_number: str
    customer_name: str
    customer_phone: str
    city: Optional[str] = None
    shipping_address: str
    status: OrderStatus
    payment_method: str
    subtotal: float
    discount_amount: float  # coupon
    promotion_discount: float = 0  # cart offers (shipping waivers are in applied_promotions)
    shipping_fee: float
    total_amount: float
    note: Optional[str]
    created_at: datetime
    items: List[OnlineOrderItemOut]
    applied_promotions: List[OrderPromotionOut] = []

    @computed_field
    @property
    def next_statuses(self) -> List[OrderStatus]:
        """Where staff can move this order from its current status."""
        return ORDER_TRANSITIONS[self.status]


class OnlineOrderStatusUpdate(BaseModel):
    status: OrderStatus  # only the enum's values are accepted (422 otherwise)


class OrderStatusChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: OrderStatus
    to_status: OrderStatus
    changed_by: str
    revenue_change: float
    units_restored: int
    created_at: datetime


# ---------------- Online store: customer returns ----------------
class ReturnItemIn(BaseModel):
    order_item_id: str
    quantity: int = Field(ge=1, le=10000)
    restock: bool


class ReturnIn(BaseModel):
    items: List[ReturnItemIn] = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=200)
    note: Optional[str] = Field(default=None, max_length=1000)
    returned_on: date

    @field_validator("reason")
    @classmethod
    def _reason_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("اكتبي سبب المرتجع")
        return v


class ReturnCreate(ReturnIn):
    # generated once per submission by the admin page (retries reuse it)
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ReturnPreviewLine(BaseModel):
    order_item_id: str
    product_name: str
    quantity: int
    restock: bool
    amount: float


class ReturnPreview(BaseModel):
    lines: List[ReturnPreviewLine]
    units: int
    units_restocked: int
    merchandise_value: float
    revenue_reversed: float
    shipping_refunded: float = 0  # shipping is never refunded by a return


class ReturnItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    order_item_id: str
    product_id: str
    quantity: int
    restock: bool
    amount: float


class OrderReturnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    reason: str
    note: Optional[str]
    returned_on: date
    processed_by: str
    merchandise_value: float
    revenue_reversed: float
    created_at: datetime
    items: List[ReturnItemOut]


class ReturnableLine(BaseModel):
    order_item_id: str
    product_id: str
    product_name: str
    ordered: int
    returned: int
    restocked: int
    returnable: int
    unit_value: float  # what one unit is worth back (after offers and coupon)


class OrderReturnsSummary(BaseModel):
    order_id: str
    status: OrderStatus
    can_return: bool
    reason_if_not: Optional[str] = None
    lines: List[ReturnableLine]
    returns: List[OrderReturnOut]
    merchandise_total: float
    merchandise_returned: float
    revenue_reversed: float
    shipping_fee: float
    fully_returned: bool


# ---------------- Settings: integrations (app/integrations.py) ----------------
class IntegrationCheck(BaseModel):
    name: str
    status: Literal["ok", "warn", "fail", "info"]
    detail: str


class StorefrontCheck(BaseModel):
    checked_at: datetime
    url: Optional[str]
    reachable: bool
    pixel_id: Optional[str]           # the Pixel ID the live storefront serves
    checks: List[IntegrationCheck]


class PixelEvent(BaseModel):
    name: str
    trigger: str
    server_side_data: bool            # True: this backend can see which orders qualify


class EligibleWindow(BaseModel):
    orders: int
    value: float


class PurchaseEligible(BaseModel):
    last_7_days: EligibleWindow
    last_30_days: EligibleWindow
    all_time: EligibleWindow
    last_delivered_at: Optional[datetime]
    undated: int                      # delivered before the status audit existed (dated by last update)


class MetaPixelStatus(BaseModel):
    storefront_url: Optional[str]
    last_check: Optional[StorefrontCheck]   # in memory only; None after a restart
    events: List[PixelEvent]
    purchase_eligible: PurchaseEligible
    browser_events_measured: bool     # always False: browser events go straight to Meta
    meta_received_measured: bool      # always False: needs a Meta API token (none configured)
    events_manager_url: str


# ---------------- Online store: sales analytics ----------------
class RevenuePoint(BaseModel):
    date: str
    total: float


class TopProduct(BaseModel):
    product_name: str
    quantity_sold: int
    revenue: float


class SalesAnalytics(BaseModel):
    source: str                       # echoes back "all" / "online" / "b2b"
    total_revenue: float              # recognized: completed + paid website orders
    total_orders: int                 # orders behind total_revenue
    b2b_sales: float = 0              # booked B2B sales — NOT part of total_revenue
    returns_total: float = 0          # reversed by customer returns (already netted out of total_revenue)
    partially_returned_orders: int = 0
    fully_returned_orders: int = 0
    orders_by_status: dict[str, int]
    revenue_last_30_days: List[RevenuePoint]
    top_products: List[TopProduct]


# ---------------- Online store: offers ----------------
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _offer_end(value):
    """`expires_at` may be sent as a date ("2026-10-15": the offer's last
    day) or as an explicit timestamp. A date means the offer runs through
    that whole day in Cairo, so it's stored as the instant that day ends
    (the start of the next Cairo day — see app/cairo_time.py). An explicit
    timestamp is kept exactly as given."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return cairo_time.end_of_cairo_day(value)
    if isinstance(value, str) and _DATE_ONLY.match(value.strip()):
        return cairo_time.end_of_cairo_day(date.fromisoformat(value.strip()))
    return value


class OfferCreate(BaseModel):
    product_id: str
    title: str
    offer_price: float = Field(..., gt=0)
    expires_at: Optional[datetime] = None
    # False = saved switched off (e.g. a copy) — doesn't change any price yet.
    is_active: bool = True

    _end_of_day = field_validator("expires_at", mode="before")(_offer_end)


class OfferUpdate(BaseModel):
    title: Optional[str] = None
    offer_price: Optional[float] = Field(None, gt=0)
    is_active: Optional[bool] = None
    expires_at: Optional[datetime] = None

    _required = field_validator("offer_price", "is_active", mode="before")(classmethod(lambda cls, v: _not_null(v)))

    _end_of_day = field_validator("expires_at", mode="before")(_offer_end)


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_id: str
    product_name: str
    original_price: float
    image_url: Optional[str] = None
    title: str
    offer_price: float
    is_active: bool
    expires_at: Optional[datetime]
    created_at: datetime

    @computed_field
    @property
    def is_running(self) -> bool:
        """Switched on and not past its end — the same rule the storefront
        uses to show and charge it (ecobel-website app/pricing.py)."""
        return self.is_active and cairo_time.not_ended(self.expires_at)

    @computed_field
    @property
    def ends_on(self) -> Optional[date]:
        """The last Cairo calendar day the offer runs (None: no end date)."""
        return cairo_time.last_cairo_day(cairo_time.as_utc(self.expires_at)) if self.expires_at else None

    @computed_field
    @property
    def ends_at_day_end(self) -> bool:
        """True when it ends with that whole day (set from a date); False
        for an explicit time of day, e.g. offers saved before dates meant
        "through the whole day"."""
        return bool(self.expires_at) and cairo_time.is_end_of_cairo_day(cairo_time.as_utc(self.expires_at))


# ---------------- Online store: routines ----------------
class RoutineCreate(BaseModel):
    name: str
    description: Optional[str] = None
    product_ids: List[str] = Field(..., min_length=2, max_length=3)

    _name = field_validator("name")(classmethod(lambda cls, v: _required_text("اسم الروتين مطلوب")(v)))
    _products = field_validator("product_ids")(classmethod(lambda cls, v: _distinct_products(v)))


class RoutineUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    product_ids: Optional[List[str]] = Field(None, min_length=2, max_length=3)

    _required = field_validator("name", "is_active", mode="before")(classmethod(lambda cls, v: _not_null(v)))
    _name = field_validator("name")(classmethod(lambda cls, v: _required_text("اسم الروتين مطلوب")(v)))
    _products = field_validator("product_ids")(classmethod(lambda cls, v: _distinct_products(v)))


class RoutineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    product_name: str
    sale_price: float
    image_url: Optional[str] = None


class RoutineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: Optional[str]
    is_active: bool
    items: List[RoutineItemOut]
    created_at: datetime


# ---------------- Shipping rates (delivery fee by city) ----------------
class ShippingRateCreate(BaseModel):
    city: str
    fee: float = Field(..., ge=0)


class ShippingRateUpdate(BaseModel):
    fee: Optional[float] = Field(None, ge=0)
    is_active: Optional[bool] = None

    _required = field_validator("fee", "is_active", mode="before")(classmethod(lambda cls, v: _not_null(v)))


class ShippingRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    city: str
    fee: float
    is_active: bool
    created_at: datetime


# ---------------- Reviews moderation ----------------
class ReviewAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_id: str
    product_name: str
    customer_name: str
    rating: int
    comment: Optional[str]
    is_approved: bool
    created_at: datetime


# ---------------- Online store: homepage merchandising ----------------
class FeaturedProductsUpdate(BaseModel):
    """The complete homepage selection, in display order (first = position 1)."""
    product_ids: List[str] = Field(..., max_length=8)


class FeaturedRoutinesUpdate(BaseModel):
    routine_ids: List[str] = Field(..., max_length=2)


class FeaturedProductSlot(BaseModel):
    position: int
    product: ProductOut
    # False when the product stopped being sellable after it was featured
    # (deactivated / out of stock) — the storefront skips the slot.
    is_visible: bool
    issue: Optional[str] = None


class FeaturedRoutineSlot(BaseModel):
    position: int
    routine: RoutineOut
    is_visible: bool
    issue: Optional[str] = None


# ---------------- Promotions (the Offer Builder — app/promotions.py) ----------------
def _promotion_start(value):
    """`starts_at` as a date ("2026-11-01") means from the start of that day
    in Cairo; an explicit timestamp is kept as given."""
    if isinstance(value, str) and _DATE_ONLY.match(value.strip()):
        value = date.fromisoformat(value.strip())
    if isinstance(value, date) and not isinstance(value, datetime):
        return cairo_time.end_of_cairo_day(value - timedelta(days=1))
    return value


PromotionType = Literal["bundle", "free_shipping", "percentage", "fixed_amount", "buy_x_get_y"]
PromotionStatus = Literal["draft", "active", "inactive"]


class PromotionIn(BaseModel):
    """A whole offer as the builder sends it (create and edit alike). The
    type-specific `config` is checked by app/routers/promotions.py."""
    name: str = Field(..., max_length=120)
    description: Optional[str] = Field(None, max_length=1000)
    badge_text: Optional[str] = Field(None, max_length=40)
    type: PromotionType
    status: PromotionStatus = "draft"
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    priority: int = Field(0, ge=-1000, le=1000)
    combinable: bool = False
    min_subtotal: Optional[float] = Field(None, ge=0, le=10_000_000)
    usage_limit: Optional[int] = Field(None, ge=1, le=10_000_000)
    per_customer_limit: Optional[int] = Field(None, ge=1, le=10_000)
    config: dict = {}
    eligible_product_ids: List[str] = Field([], max_length=500)
    eligible_category_ids: List[str] = Field([], max_length=200)
    reward_product_ids: List[str] = Field([], max_length=500)
    reward_category_ids: List[str] = Field([], max_length=200)
    # FIXED bundles: units per bundle of each eligible product (missing = 1).
    product_quantities: dict[str, int] = Field({}, max_length=500)

    _start = field_validator("starts_at", mode="before")(_promotion_start)
    _end = field_validator("ends_at", mode="before")(_offer_end)


class PromotionTargetOut(BaseModel):
    id: str
    name: str
    quantity: int = 1  # units per bundle (fixed bundles)


class PromotionOut(BaseModel):
    """One row of the unified Offers page. `source` "product_offer" is a
    per-product sale price (table `offers`, managed through /offers): type
    "product_price", config {product_id, offer_price, original_price}."""
    source: Literal["promotion", "product_offer"] = "promotion"
    id: str
    name: str
    description: Optional[str] = None
    badge_text: Optional[str] = None
    type: str
    status: str
    # draft / scheduled / active / expired / inactive — status plus the dates.
    state: str
    summary: str
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    priority: int
    combinable: bool
    min_subtotal: Optional[float] = None
    usage_limit: Optional[int] = None
    per_customer_limit: Optional[int] = None
    used_count: int
    # Orders (not cancelled) that received this offer.
    orders_count: int = 0
    # Used by an order: its terms can't change any more (duplicate instead).
    terms_locked: bool = False
    config: dict
    eligible_products: List[PromotionTargetOut] = []
    eligible_categories: List[PromotionTargetOut] = []
    reward_products: List[PromotionTargetOut] = []
    reward_categories: List[PromotionTargetOut] = []
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PromotionPage(BaseModel):
    items: List[PromotionOut]
    total: int
    limit: int
    offset: int
    # Offers per state for the current search/type (before the state filter):
    # total, draft, scheduled, active, expired, inactive.
    counts: dict[str, int] = {}


class PromotionPreviewItem(BaseModel):
    product_id: str
    quantity: int = Field(..., ge=1, le=100)


class PromotionPreviewIn(BaseModel):
    promotion: PromotionIn
    items: List[PromotionPreviewItem] = Field(..., min_length=1, max_length=30)
    city: Optional[str] = Field(None, max_length=100)


class PromotionPreviewLine(BaseModel):
    product_id: str
    product_name: str
    quantity: int
    unit_price: float
    line_total: float
    discount: float = 0
    free_units: int = 0


class PromotionPreviewOut(BaseModel):
    lines: List[PromotionPreviewLine]
    subtotal: float
    applied: bool
    reason: Optional[str] = None
    discount: float = 0
    shipping_fee: Optional[float] = None
    shipping_discount: float = 0
    total: float
    summary: str
    detail: dict = {}


# ---------------- Storefront settings: the announcement bar ----------------
# KEEP IDENTICAL in ecobel-accounting-system and ecobel-website (schemas.py):
# the accounting system validates what it saves, the storefront validates
# again what it serves. Structured fields only — the text is plain text (no
# markup), colours are named themes, the link is a site path or https URL.
_ANNOUNCEMENT_TEXT_MAX = 200
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _plain_text(v):
    if v is None:
        return None
    v = _CONTROL_CHARS.sub(" ", str(v)).strip()
    if "<" in v or ">" in v:
        raise ValueError("النص لازم يكون كلام عادي من غير رموز < أو >")
    return v or None


def _safe_link(v):
    if v is None or not str(v).strip():
        return None
    v = str(v).strip()
    if len(v) > 300 or any(c.isspace() or c in "<>\"'`\\" for c in v):
        raise ValueError("الرابط غير صحيح")
    if v.startswith("/") and not v.startswith("//"):
        return v  # a page of the site, e.g. /products?offers=1
    m = re.match(r"^https://([A-Za-z0-9.-]+\.[A-Za-z]{2,})(:\d+)?(/[^\s]*)?$", v)
    if not m:
        raise ValueError("الرابط لازم يبدأ بـ / (صفحة في الموقع) أو https://")
    return v


class AnnouncementBar(BaseModel):
    """The scrolling bar at the top of every storefront page."""
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    text_ar: Optional[str] = Field("أهلاً بكم في EcoBel", max_length=_ANNOUNCEMENT_TEXT_MAX)
    text_en: Optional[str] = Field(None, max_length=_ANNOUNCEMENT_TEXT_MAX)
    scrolling: bool = True
    # "auto": Arabic moves toward the left edge's opposite (enters where Arabic
    # reading starts) and English the other way; "right"/"left" force it.
    direction: Literal["auto", "right", "left"] = "auto"
    speed: Literal["slow", "normal", "fast"] = "normal"
    visibility: Literal["all", "desktop", "mobile"] = "all"
    theme: Literal["default", "brand", "light", "accent"] = "default"
    link_url: Optional[str] = None

    _texts = field_validator("text_ar", "text_en", mode="before")(_plain_text)
    _link = field_validator("link_url", mode="before")(_safe_link)

    @property
    def has_text(self) -> bool:
        return bool((self.text_ar or "").strip() or (self.text_en or "").strip())
