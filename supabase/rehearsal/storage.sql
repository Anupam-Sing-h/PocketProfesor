BEGIN;
INSERT INTO storage.objects VALUES ('materials','10000000-0000-4000-8000-000000000001/10000000-0000-4000-8000-000000000001/a.pdf');
INSERT INTO storage.objects VALUES ('materials','10000000-0000-4000-8000-000000000002/10000000-0000-4000-8000-000000000002/b.pdf');
SET LOCAL ROLE authenticated;
SET LOCAL request.jwt.claims = '{"sub":"10000000-0000-4000-8000-000000000001"}';
DO $$ BEGIN ASSERT (SELECT count(*) FROM storage.objects WHERE name LIKE '%/a.pdf') = 1; END $$;
SET LOCAL request.jwt.claims = '{"sub":"10000000-0000-4000-8000-000000000002"}';
DO $$
BEGIN
    ASSERT (SELECT count(*) FROM storage.objects) = 1;
    ASSERT NOT EXISTS (SELECT FROM storage.objects WHERE name LIKE '%/a.pdf');
    BEGIN
        INSERT INTO storage.objects VALUES ('materials','10000000-0000-4000-8000-000000000002/10000000-0000-4000-8000-000000000002/new.pdf');
        RAISE EXCEPTION 'unreserved upload accepted';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    DELETE FROM storage.objects;
    ASSERT NOT FOUND;
    UPDATE storage.objects SET name='changed';
    ASSERT NOT FOUND;
    BEGIN
        INSERT INTO storage.objects VALUES ('materials','10000000-0000-4000-8000-000000000002/10000000-0000-4000-8000-000000000001/b.pdf');
        RAISE EXCEPTION 'foreign parent accepted';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
SET LOCAL ROLE anon;
DO $$ BEGIN ASSERT NOT EXISTS (SELECT FROM storage.objects); END $$;
RESET ROLE;
DO $$
BEGIN
    ASSERT (SELECT count(*) FROM storage.objects) = 2;
    ASSERT (SELECT count(*) FROM quiz_attempts) = 2;
    ASSERT (SELECT count(*) FROM study_versions WHERE active AND kind='quiz') = 2;
    ASSERT (SELECT count(*) FROM study_progress WHERE quiz_attempts=1) = 2;
    ASSERT (SELECT count(*) FROM public.contents WHERE status='ready') >= 2;
END $$;
COMMIT;
\echo Storage metadata RLS passed. SQL confirmed two objects, two active quizzes and two attempts.
