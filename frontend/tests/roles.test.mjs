// Staff roles in the admin UI (src/lib/roles.ts). The API enforces them;
// these check the menu and redirects match it. Run: npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { canOpen, homeFor, isStaffRole } from '../src/lib/roles.ts';

test('admin opens every page', () => {
  for (const path of ['/', '/products', '/finance', '/reports', '/online-orders', '/settings/integrations']) {
    assert.equal(canOpen('admin', path), true, path);
  }
});

test('orders opens website orders only', () => {
  assert.equal(canOpen('orders', '/online-orders'), true);
  for (const path of ['/', '/products', '/finance', '/reports', '/coupons', '/online-orders-export', '/sales-analytics']) {
    assert.equal(canOpen('orders', path), false, path);
  }
});

test('each role lands on a page it can open', () => {
  assert.equal(homeFor('admin'), '/');
  assert.equal(homeFor('orders'), '/online-orders');
  for (const role of ['admin', 'orders']) assert.equal(canOpen(role, homeFor(role)), true);
});

test('only known roles are accepted', () => {
  assert.equal(isStaffRole('orders'), true);
  assert.equal(isStaffRole('owner'), false);
  assert.equal(isStaffRole(null), false);
});
