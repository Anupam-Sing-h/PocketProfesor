BEGIN;
SET LOCAL search_path = pg_catalog, public;
DO $$
DECLARE
    lesson constant uuid := '10000000-0000-4000-8000-000000000001';
    other constant uuid := '10000000-0000-4000-8000-000000000002';
    x constant vector := (ARRAY[1,0] || array_fill(0, ARRAY[766]))::vector;
    y constant vector := (ARRAY[0,1] || array_fill(0, ARRAY[766]))::vector;
BEGIN
    IF current_database() !~ '^pp0_src_[0-9a-f]{8}$' OR inet_client_addr() IS NOT NULL THEN
        RAISE EXCEPTION 'Fixture requires a disposable source database over a local socket';
    END IF;

    INSERT INTO contents (id, title, source_type, raw_text, status) VALUES
        (lesson, 'Axes', 'pdf', 'X is horizontal. Y is vertical.', 'ready'),
        (other, 'Control', 'pdf', 'Separate document.', 'ready');
    INSERT INTO chunks (id, content_id, chunk_text, chunk_index, embedding) VALUES
        ('20000000-0000-4000-8000-000000000001', lesson, 'X is horizontal.', 0, x),
        ('20000000-0000-4000-8000-000000000002', lesson, 'Y is vertical.', 1, y),
        ('20000000-0000-4000-8000-000000000003', other, 'Separate document.', 0, x);
    PERFORM setval('public.flashcards_id_seq', 41, false);
    PERFORM setval('public.quizzes_id_seq', 42, false);
    INSERT INTO flashcards (content_id, front, back, order_index) VALUES
        (lesson, 'Horizontal axis?', 'X', 0);
    INSERT INTO quizzes (content_id, question, options, correct_answer, explanation, order_index) VALUES
        (lesson, 'Vertical axis?',
         '["A. X","B. Y","C. Both","D. Neither"]', 'B', 'Y is vertical.', 0);
    INSERT INTO chat_history (id, content_id, session_id, role, message) VALUES
        ('50000000-0000-4000-8000-000000000001', lesson, 'sample', 'user', 'Which axis is vertical?');
    INSERT INTO study_progress (id, content_id, flashcards_reviewed, quiz_score, quiz_attempts) VALUES
        ('60000000-0000-4000-8000-000000000001', lesson, 1, 37.5, 1);
END;
$$;
COMMIT;
