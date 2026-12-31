BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL search_path = pg_catalog;

WITH relations AS (
    SELECT c.*, n.nspname
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname IN ('public', 'storage') AND c.relkind IN ('r','p','v','m','S')
), inventory AS (
    SELECT 'server' AS kind, current_setting('server_version') AS item
    UNION ALL
    SELECT 'extension', n.nspname || '.' || e.extname || ' ' || e.extversion
    FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace
    UNION ALL
    SELECT 'relation', format('%s kind=%s rls=%s forced=%s acl_entries=%s',
        oid::regclass, relkind, relrowsecurity, relforcerowsecurity,
        coalesce(cardinality(relacl)::text, 'default')) FROM relations
    UNION ALL
    SELECT 'column', format('%s.%I %s required=%s default=%s identity=%s',
        r.oid::regclass, a.attname, format_type(a.atttypid,a.atttypmod),
        a.attnotnull, a.atthasdef, a.attidentity)
    FROM relations r JOIN pg_attribute a ON r.oid = a.attrelid
    WHERE a.attnum > 0 AND NOT a.attisdropped
    UNION ALL
    SELECT 'constraint', format('%s %I type=%s target=%s delete=%s validated=%s',
        c.conrelid::regclass,c.conname,c.contype,c.confrelid::regclass,c.confdeltype,c.convalidated)
    FROM pg_constraint c JOIN relations r ON r.oid = c.conrelid
    UNION ALL
    SELECT 'index', format('%s %s method=%s unique=%s valid=%s',
        i.indrelid::regclass,i.indexrelid::regclass,a.amname,i.indisunique,i.indisvalid)
    FROM pg_index i JOIN relations r ON r.oid = i.indrelid
    JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_am a ON a.oid=c.relam
    UNION ALL
    SELECT 'policy', format('%I.%I %I %s %s',schemaname,tablename,policyname,cmd,permissive)
    FROM pg_policies WHERE schemaname IN ('public','storage')
    UNION ALL
    SELECT 'routine', format('%s returns=%s definer=%s acl_entries=%s',
        p.oid::regprocedure,pg_get_function_result(p.oid),p.prosecdef,
        coalesce(cardinality(p.proacl)::text,'default'))
    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname IN ('public','storage') AND NOT EXISTS (
        SELECT 1 FROM pg_depend d WHERE d.classid='pg_proc'::regclass
        AND d.objid=p.oid AND d.deptype='e')
)
SELECT kind,item FROM inventory ORDER BY kind,item;
ROLLBACK;
