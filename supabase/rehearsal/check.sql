BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, public;
SET LOCAL ivfflat.probes = 100;
DO $$
DECLARE
    lesson constant uuid := '10000000-0000-4000-8000-000000000001';
    counts bigint[];
    hits uuid[];
    scores float8[];
BEGIN
    IF current_database() !~ '^pp0_(src|dst)_[0-9a-f]{8}$' OR inet_client_addr() IS NOT NULL THEN
        RAISE EXCEPTION 'Check requires a disposable database over a local socket';
    END IF;
    counts := ARRAY[(SELECT count(*) FROM contents), (SELECT count(*) FROM chunks),
                     (SELECT count(*) FROM flashcards), (SELECT count(*) FROM quizzes),
                     (SELECT count(*) FROM chat_history), (SELECT count(*) FROM study_progress)];
    IF counts IS DISTINCT FROM ARRAY[2,3,1,1,1,1]::bigint[] THEN
        RAISE EXCEPTION 'Unexpected row counts %', counts;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM contents c
        JOIN flashcards f ON f.content_id = c.id
        JOIN quizzes q ON q.content_id = c.id
        JOIN chat_history h ON h.content_id = c.id
        JOIN study_progress p ON p.content_id = c.id
        WHERE c.id = lesson AND c.title = 'Axes' AND c.raw_text = 'X is horizontal. Y is vertical.'
          AND f.id = 41 AND f.back = 'X'
          AND q.id = 42 AND q.correct_answer = 'B'
          AND h.session_id = 'sample' AND p.quiz_score = 37.5
    ) THEN
        RAISE EXCEPTION 'Missing lesson or linked study data';
    END IF;
    IF NOT (SELECT last_value = 41 AND is_called FROM flashcards_id_seq)
       OR NOT (SELECT last_value = 42 AND is_called FROM quizzes_id_seq)
       OR (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace
           AND relkind='r' AND NOT relrowsecurity AND NOT relforcerowsecurity
           AND has_table_privilege('anon', oid, 'SELECT')
           AND has_table_privilege('authenticated', oid, 'DELETE')) <> 6
       OR (SELECT count(*) FROM pg_constraint WHERE connamespace='public'::regnamespace
           AND contype='f' AND confdeltype='c') <> 5
       OR NOT has_function_privilege('anon','public.match_chunks(vector,integer,uuid)','EXECUTE')
       OR EXISTS (SELECT FROM pg_policies WHERE schemaname='public') THEN
        RAISE EXCEPTION 'Legacy schema or sequence mismatch';
    END IF;
    SELECT array_agg(id ORDER BY ord), array_agg(similarity ORDER BY ord)
    INTO hits, scores
    FROM match_chunks((ARRAY[1] || array_fill(0, ARRAY[767]))::vector, 3, lesson)
         WITH ORDINALITY AS m(id, content_id, chunk_text, chunk_index, metadata, similarity, ord);
    IF hits IS DISTINCT FROM ARRAY['20000000-0000-4000-8000-000000000001',
                                  '20000000-0000-4000-8000-000000000002']::uuid[]
       OR scores IS DISTINCT FROM ARRAY[1,0]::float8[] THEN
        RAISE EXCEPTION 'Unexpected search results % with scores %', hits, scores;
    END IF;
    RAISE NOTICE 'counts=% lesson=Axes linked=true hits=% scores=%', counts, hits, scores;
END;
$$;
ROLLBACK;

BEGIN;
SET LOCAL search_path = pg_catalog, public;
DO $$
DECLARE
    lesson constant uuid := '10000000-0000-4000-8000-000000000001';
BEGIN
    IF current_database() !~ '^pp0_(src|dst)_[0-9a-f]{8}$' OR inet_client_addr() IS NOT NULL
       OR current_setting('listen_addresses') <> '' THEN
        RAISE EXCEPTION 'Constraint probes require the isolated lab';
    END IF;
    BEGIN
        INSERT INTO study_progress(content_id) VALUES (lesson);
        RAISE EXCEPTION 'Duplicate progress was accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO study_progress(content_id) VALUES ('10000000-0000-4000-8000-000000000099');
        RAISE EXCEPTION 'Orphan progress was accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        UPDATE contents SET status='invalid' WHERE id=lesson;
        RAISE EXCEPTION 'Invalid status was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    DELETE FROM contents WHERE id=lesson;
    IF NOT FOUND OR EXISTS (SELECT FROM chunks WHERE content_id=lesson)
       OR EXISTS (SELECT FROM flashcards WHERE content_id=lesson)
       OR EXISTS (SELECT FROM quizzes WHERE content_id=lesson)
       OR EXISTS (SELECT FROM study_progress WHERE content_id=lesson)
       OR EXISTS (SELECT FROM chat_history WHERE content_id=lesson)
       OR (SELECT count(*) FROM chunks) <> 1 THEN
        RAISE EXCEPTION 'Cascades failed or affected the other lesson';
    END IF;
    RAISE NOTICE 'Constraints passed: uniqueness, orphan rejection, status, five cascades';
END;
$$;
ROLLBACK;
