BEGIN;

-- Cached downloads can outlive the lesson row. Keep originals unavailable to user sessions.
DROP POLICY own_material_files ON storage.objects;
CREATE POLICY materials_no_direct_reads ON storage.objects AS RESTRICTIVE
    FOR SELECT TO anon, authenticated
    USING (bucket_id <> 'materials');

COMMIT;
