// Staff roles (backend: users.role + users.permissions, enforced by
// app/auth.py). The UI only hides what the API would refuse anyway.
//
//   admin   — every page; the only role that changes data (and the only one
//             that opens Settings).
//   orders  — website orders and their returns, and can work on them.
//   viewer  — READ-ONLY on the pages an admin ticked for the account.

export type StaffRole = 'admin' | 'orders' | 'viewer';

export const ROLE_LABELS: Record<StaffRole, string> = {
  admin: 'الإدارة',
  orders: 'مسؤول أوردرات',
  viewer: 'عرض فقط',
};

/** Pages an admin can tick for a viewer. `key` is what the API stores
 *  (backend auth.SECTION_READS); `path` is the page's route. */
export const SECTIONS = [
  { key: 'dashboard', label: 'لوحة التحكم', path: '/' },
  { key: 'products', label: 'المنتجات والمخزون', path: '/products' },
  { key: 'categories', label: 'الفئات', path: '/categories' },
  { key: 'b2b', label: 'مبيعات الجملة B2B', path: '/b2b' },
  { key: 'free_distribution', label: 'التوزيع المجاني', path: '/free-distribution' },
  { key: 'finance', label: 'المصروفات والإيرادات', path: '/finance' },
  { key: 'reports', label: 'التقارير', path: '/reports' },
  { key: 'online_orders', label: 'طلبات الموقع', path: '/online-orders' },
  { key: 'merchandising', label: 'واجهة المتجر', path: '/merchandising' },
  { key: 'offers', label: 'العروض', path: '/offers' },
  { key: 'routines', label: 'الروتين', path: '/routines' },
  { key: 'coupons', label: 'الكوبونات', path: '/coupons' },
  { key: 'shipping_rates', label: 'أسعار الشحن', path: '/shipping-rates' },
  { key: 'reviews', label: 'تقييمات المنتجات', path: '/reviews' },
  { key: 'sales_analytics', label: 'تحليلات المبيعات', path: '/sales-analytics' },
] as const;

/** Pages an orders account may open. */
const ORDERS_PAGES = ['/online-orders'];

function onPage(path: string, page: string): boolean {
  if (page === '/') return path === '/';
  return path === page || path.startsWith(page + '/');
}

export function isStaffRole(value: unknown): value is StaffRole {
  return value === 'admin' || value === 'orders' || value === 'viewer';
}

export function canOpen(role: StaffRole, path: string, permissions: readonly string[] = []): boolean {
  if (role === 'admin') return true;
  if (role === 'orders') return ORDERS_PAGES.some((page) => onPage(path, page));
  return SECTIONS.some((s) => permissions.includes(s.key) && onPage(path, s.path));
}

/** Where the account lands after sign-in, or when it opens a page it can't. */
export function homeFor(role: StaffRole, permissions: readonly string[] = []): string {
  if (role === 'admin') return '/';
  if (role === 'orders') return '/online-orders';
  // A viewer's first ticked page, in the menu's order ('/' if none: the
  // layout then shows an empty menu rather than looping).
  return SECTIONS.find((s) => permissions.includes(s.key))?.path ?? '/';
}

/** A viewer reads only; the API refuses their changes. */
export function isReadOnly(role: StaffRole | null): boolean {
  return role === 'viewer';
}
