-- 2026-12-27 — Read-only staff permissions: a third role, "viewer" (عرض فقط),
-- and the list of pages it may read.
-- STATUS: NOT YET APPLIED. Run it in the Supabase SQL editor BEFORE deploying
-- the accounting API that selects users.permissions (the same order as
-- 2026-12-15_staff_roles.sql: schema first, then code).
--
-- Additive: one new column with a default, so every existing account keeps
-- exactly the access it has today ("admin" and "orders" accounts get an empty
-- list, which they never read). The role CHECK is widened, not narrowed.
-- users has RLS on and no Data API privileges; neither changes.
--
--   * users.permissions — comma-separated page keys for a "viewer", e.g.
--                         'products,online_orders'. Empty for admin/orders.
--                         Valid keys live in backend/app/auth.py (SECTION_READS)
--                         and are validated by the API, not by the database.

BEGIN;

ALTER TABLE public.users
    ADD COLUMN permissions text NOT NULL DEFAULT '';

ALTER TABLE public.users DROP CONSTRAINT users_role_check;
ALTER TABLE public.users
    ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'orders', 'viewer'));

COMMIT;

-- Verify:
--   SELECT username, role, permissions FROM public.users ORDER BY username;
--   -- every row keeps its role; permissions is '' everywhere.
--
-- Rollback (deploy code that no longer reads users.permissions first, and move
-- any "viewer" account to another role — the old CHECK refuses 'viewer'):
--   BEGIN;
--   UPDATE public.users SET role = 'orders' WHERE role = 'viewer';
--   ALTER TABLE public.users DROP CONSTRAINT users_role_check;
--   ALTER TABLE public.users
--       ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'orders'));
--   ALTER TABLE public.users DROP COLUMN permissions;
--   COMMIT;
