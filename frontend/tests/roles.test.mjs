// Staff roles in the admin UI (src/lib/roles.ts). The API enforces them;
// these check the menu and redirects match it. Run: npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { canOpen, homeFor, isReadOnly, isStaffRole, SECTIONS } from '../src/lib/roles.ts';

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

test('a viewer opens only the pages ticked for the account', () => {
  const pages = ['products', 'online_orders'];
  assert.equal(canOpen('viewer', '/products', pages), true);
  assert.equal(canOpen('viewer', '/online-orders', pages), true);
  for (const path of ['/', '/finance', '/reports', '/coupons', '/settings/staff', '/settings/integrations']) {
    assert.equal(canOpen('viewer', path, pages), false, path);
  }
  assert.equal(canOpen('viewer', '/products'), false, 'no pages ticked means nothing opens');
  // The dashboard is "/" and must not match every path.
  assert.equal(canOpen('viewer', '/finance', ['dashboard']), false);
  assert.equal(canOpen('viewer', '/', ['dashboard']), true);
});

test('settings are never open to a viewer, whatever is ticked', () => {
  const all = SECTIONS.map((s) => s.key);
  assert.equal(canOpen('viewer', '/settings/staff', all), false);
  assert.equal(canOpen('viewer', '/settings/integrations', all), false);
});

test('a viewer lands on their first ticked page and is read-only', () => {
  assert.equal(homeFor('viewer', ['finance', 'products']), '/products');
  assert.equal(canOpen('viewer', homeFor('viewer', ['finance']), ['finance']), true);
  assert.equal(isReadOnly('viewer'), true);
  assert.equal(isReadOnly('admin'), false);
  assert.equal(isReadOnly('orders'), false);
  assert.equal(isReadOnly(null), false);
});

test('every ticked page key has a real route in the menu', () => {
  for (const s of SECTIONS) assert.equal(canOpen('viewer', s.path, [s.key]), true, s.key);
});

test('only known roles are accepted', () => {
  assert.equal(isStaffRole('viewer'), true);
  assert.equal(isStaffRole('orders'), true);
  assert.equal(isStaffRole('owner'), false);
  assert.equal(isStaffRole(null), false);
});
