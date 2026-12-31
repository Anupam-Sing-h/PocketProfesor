BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';

WITH rel AS (
    SELECT * FROM pg_class
    WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r','S','v','m','p')
), items(kind, detail) AS (
    SELECT 'column', concat_ws('|',r.relname,a.attname,format_type(a.atttypid,a.atttypmod),
        a.attnotnull,a.attidentity,pg_get_expr(d.adbin,d.adrelid))
    FROM rel r JOIN pg_attribute a ON a.attrelid=r.oid
    LEFT JOIN pg_attrdef d ON d.adrelid=r.oid AND d.adnum=a.attnum
    WHERE a.attnum>0 AND NOT a.attisdropped
    UNION ALL
    SELECT 'constraint', concat_ws('|',conname,pg_get_constraintdef(oid))
    FROM pg_constraint WHERE connamespace='public'::regnamespace
    UNION ALL
    SELECT 'index', indexdef FROM pg_indexes WHERE schemaname='public'
    UNION ALL
    SELECT 'access', concat_ws('|',relname,relrowsecurity,relforcerowsecurity,relacl)
    FROM rel
    UNION ALL
    SELECT 'sequence', concat_ws('|',sequencename,data_type,start_value,min_value,max_value,increment_by,cycle,cache_size)
    FROM pg_sequences WHERE schemaname='public'
    UNION ALL
    SELECT 'rpc', concat_ws('|',proacl,prosecdef,proconfig,
        regexp_replace(pg_get_functiondef(oid), '[[:space:]]+', '', 'g'))
    FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname='match_chunks'
    UNION ALL
    SELECT 'defaults', concat_ws('|',defaclobjtype,defaclacl)
    FROM pg_default_acl WHERE defaclnamespace='public'::regnamespace AND defaclrole='postgres'::regrole
    UNION ALL
    SELECT 'vector', concat_ws('|',extnamespace::regnamespace,extversion)
    FROM pg_extension WHERE extname='vector'
)
SELECT kind, count(*) AS objects,
       encode(sha256(convert_to(string_agg(detail, E'\n' ORDER BY detail COLLATE "C"), 'UTF8')), 'hex') AS digest
FROM items GROUP BY kind ORDER BY kind COLLATE "C";
ROLLBACK;
