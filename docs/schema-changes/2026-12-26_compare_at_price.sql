-- 2026-12-26 — "السعر قبل الخصم": products.compare_at_price.
-- STATUS: applied to the shared Supabase project on 2026-12-26 (after owner
-- approval; column type, CHECK and RLS verified, all 21 existing products
-- have it NULL). The admin and storefront code from this change on select it.
--
-- Additive: one nullable column on products. No existing row changes (all NULL
-- = nothing struck through). products already has RLS on and no Data API
-- privileges (2026-10-10_data_api_lockdown.sql); a new column changes neither.
--
--   * products.compare_at_price — the price shown struck through on the
--     storefront next to the real price. DISPLAY ONLY: orders, product offers,
--     promotions, reports and stock all keep using products.sale_price.
--     When set it is above sale_price (the admin enforces it; the CHECK below
--     backs that up). A running product offer takes the strike-through's place:
--     the storefront then strikes sale_price, never this column.

BEGIN;

ALTER TABLE public.products
    ADD COLUMN compare_at_price double precision;

ALTER TABLE public.products
    ADD CONSTRAINT products_compare_at_price_check
    CHECK (compare_at_price IS NULL OR compare_at_price > sale_price);

COMMIT;

-- Verify:
--   SELECT count(*) FROM public.products WHERE compare_at_price IS NOT NULL;   -- 0 until filled
--
-- Rollback (deploy code that no longer reads the column first):
--   BEGIN;
--   ALTER TABLE public.products DROP CONSTRAINT products_compare_at_price_check;
--   ALTER TABLE public.products DROP COLUMN compare_at_price;
--   COMMIT;
