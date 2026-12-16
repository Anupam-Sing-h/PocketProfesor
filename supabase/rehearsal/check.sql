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
          AND f.id = '30000000-0000-4000-8000-000000000001' AND f.back = 'X'
          AND q.id = '40000000-0000-4000-8000-000000000001' AND q.correct_answer = 'B'
          AND h.session_id = 'sample' AND p.quiz_score = 37.5
    ) THEN
        RAISE EXCEPTION 'Missing lesson or linked study data';
    END IF;
    SELECT array_agg(id ORDER BY ord), array_agg(similarity ORDER BY ord)
    INTO hits, scores
    FROM match_chunks((ARRAY[1] || array_fill(0, ARRAY[767]))::vector, 3, lesson)
         WITH ORDINALITY AS m(id, chunk_text, chunk_index, metadata, similarity, ord);
    IF hits IS DISTINCT FROM ARRAY['20000000-0000-4000-8000-000000000001',
                                  '20000000-0000-4000-8000-000000000002']::uuid[]
       OR scores IS DISTINCT FROM ARRAY[1,0]::float8[] THEN
        RAISE EXCEPTION 'Unexpected search results % with scores %', hits, scores;
    END IF;
    RAISE NOTICE 'counts=% lesson=Axes linked=true hits=% scores=%', counts, hits, scores;
END;
$$;
ROLLBACK;
