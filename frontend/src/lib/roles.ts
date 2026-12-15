// Staff roles (backend: users.role, enforced by auth.require_admin /
// auth.require_orders). The UI only hides what the API would refuse anyway.

export type StaffRole = 'admin' | 'orders';

export const ROLE_LABELS: Record<StaffRole, string> = {
  admin: 'الإدارة',
  orders: 'مسؤول أوردرات',
};

/** Pages an orders account may open; admin opens everything. */
const ORDERS_PAGES = ['/online-orders'];

export function isStaffRole(value: unknown): value is StaffRole {
  return value === 'admin' || value === 'orders';
}

export function canOpen(role: StaffRole, path: string): boolean {
  if (role === 'admin') return true;
  return ORDERS_PAGES.some((page) => path === page || path.startsWith(page + '/'));
}

/** Where the account lands after sign-in, or when it opens a page it can't. */
export function homeFor(role: StaffRole): string {
  return role === 'orders' ? '/online-orders' : '/';
}
