-- Hosted storage for the 2 December demo: accept the Brave page route and whole pages.
-- Two edits to public.c2_memory, made by rewriting its live definition so nothing else changes:
--   1. observation route 'browser-page' (nbweb) is allowed next to selected-file, page-api and screen-ocr;
--   2. an import may carry up to 200 notes instead of 12, because nb saves every sentence of a page.
-- Run once, after c2.sql. It stops if either expected text is missing, so a second run changes nothing.
do $$
declare
    d text;
    e text;
begin
    select pg_get_functiondef(p.oid) into d
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public' and p.proname = 'c2_memory';
    e := replace(d, '(''selected-file'',''page-api'',''screen-ocr'')',
                    '(''selected-file'',''page-api'',''screen-ocr'',''browser-page'')');
    if e = d then raise exception 'route list not found: already applied or c2.sql differs'; end if;
    d := replace(e, 'jsonb_array_length(pieces)>12', 'jsonb_array_length(pieces)>200');
    if d = e then raise exception 'note cap not found: already applied or c2.sql differs'; end if;
    execute d;
end
$$;
