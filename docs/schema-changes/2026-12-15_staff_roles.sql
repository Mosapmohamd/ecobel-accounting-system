-- 2026-12-15 — Staff roles: "admin" (الإدارة) and "orders" (مسؤول أوردرات).
-- STATUS: applied to the shared Supabase project on 2026-12-15 (after owner
-- approval; column, default and CHECK verified, all 14 existing accounts are
-- 'admin', RLS still on with no policies). The accounting API from this
-- change on needs it: its models select users.role.
--
-- Additive: one new column on users with a default, so every existing
-- account becomes "admin" and keeps the access it has today. No other table
-- or row changes. users already has RLS on and no Data API privileges
-- (2026-10-10_data_api_lockdown.sql); a new column changes neither.
--
--   * users.role — "admin": every page and endpoint;
--                  "orders": website orders, their status history and
--                  returns only (/online-orders…).
--     Set per account with: python create_admin.py <username> --role orders

BEGIN;

ALTER TABLE public.users
    ADD COLUMN role varchar(16) NOT NULL DEFAULT 'admin';

ALTER TABLE public.users
    ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'orders'));

COMMIT;

-- Verify:
--   SELECT username, role FROM public.users ORDER BY username;   -- all 'admin'
--
-- Rollback (deploy code that no longer reads users.role first):
--   BEGIN;
--   ALTER TABLE public.users DROP CONSTRAINT users_role_check;
--   ALTER TABLE public.users DROP COLUMN role;
--   COMMIT;
