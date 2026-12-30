BEGIN;

CREATE FUNCTION public.flashcard_review_queue(p_content_id uuid DEFAULT NULL)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    WITH active AS (
        SELECT * FROM public.active_flashcard_reviews
        WHERE owner_id = (SELECT study_private.owner_uid())
          AND (p_content_id IS NULL OR content_id = p_content_id)
    ), summary AS (
        SELECT count(*) FILTER (WHERE due_at IS NULL OR due_at <= statement_timestamp()) AS due_count,
               min(due_at) FILTER (WHERE due_at > statement_timestamp()) AS next_due_at
        FROM active
    ), batch AS (
        SELECT * FROM active WHERE due_at IS NULL OR due_at <= statement_timestamp()
        ORDER BY due_at NULLS LAST, stable_card_id LIMIT 30
    )
    SELECT jsonb_build_object(
        'due_count', due_count, 'next_due_at', next_due_at,
        'checked_at', statement_timestamp(),
        'cards', coalesce((
            SELECT jsonb_agg(jsonb_build_object(
                'id', c.id, 'stable_card_id', c.stable_card_id,
                'content_id', c.content_id, 'version_id', c.version_id, 'order_index', c.order_index,
                'front', c.front, 'back', c.back, 'difficulty', c.difficulty,
                'lesson_title', lesson.title, 'due_at', b.due_at
            ) ORDER BY b.due_at NULLS LAST, b.stable_card_id)
            FROM batch b JOIN public.flashcards c
                USING (owner_id, content_id, version_id, stable_card_id)
            JOIN public.contents lesson ON (lesson.owner_id, lesson.id) = (c.owner_id, c.content_id)
        ), '[]'::jsonb)
    ) FROM summary;
$$;

CREATE FUNCTION study_private.add_quiz_review_card(p_content_id uuid, p_version_id uuid, p_question_id bigint)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller_id uuid := study_private.owner_uid();
    question_text text;
    answer_text text;
    current_deck uuid;
    existing_cards jsonb;
BEGIN
    PERFORM 1 FROM public.contents
    WHERE owner_id = caller_id AND id = p_content_id AND status = 'ready' FOR UPDATE;
    IF NOT FOUND THEN RETURN 'missing'; END IF;

    SELECT q.question, q.correct_answer INTO question_text, answer_text
    FROM public.quizzes q
    WHERE (q.owner_id, q.content_id, q.version_id, q.id) = (caller_id, p_content_id, p_version_id, p_question_id)
      AND EXISTS (
          SELECT FROM public.quiz_attempts a
          WHERE (a.owner_id, a.content_id, a.version_id) = (q.owner_id, q.content_id, q.version_id)
            AND a.answers->>q.id::text <> q.correct_answer
      );
    IF NOT FOUND THEN RETURN 'missing'; END IF;

    SELECT id INTO current_deck FROM public.study_versions
    WHERE owner_id = caller_id AND content_id = p_content_id AND kind = 'flashcards' AND active;
    IF EXISTS (
        SELECT FROM public.flashcards c
        WHERE (c.owner_id, c.content_id, c.version_id) = (caller_id, p_content_id, current_deck)
          AND lower(btrim(regexp_replace(c.front, '[[:space:]]+', ' ', 'g')))
            = lower(btrim(regexp_replace(question_text, '[[:space:]]+', ' ', 'g')))
    ) THEN RETURN 'already_added'; END IF;

    SELECT coalesce(jsonb_agg(jsonb_build_object('front', front, 'back', back, 'difficulty', difficulty)
        ORDER BY order_index), '[]'::jsonb) INTO existing_cards
    FROM public.flashcards
    WHERE (owner_id, content_id, version_id) = (caller_id, p_content_id, current_deck);

    -- Keep previous versions readable for review receipts and reuse the stable IDs for copied cards.
    PERFORM study_private.activate_study_set(p_content_id, 'flashcards', gen_random_uuid(),
        existing_cards || jsonb_build_array(jsonb_build_object(
            'front', question_text, 'back', answer_text, 'difficulty', 'medium'
        )));
    RETURN 'added';
END $$;

CREATE FUNCTION public.add_quiz_review_card(p_content_id uuid, p_version_id uuid, p_question_id bigint)
RETURNS text LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.add_quiz_review_card(p_content_id, p_version_id, p_question_id);
$$;

REVOKE ALL ON FUNCTION public.flashcard_review_queue(uuid), study_private.add_quiz_review_card(uuid, uuid, bigint),
    public.add_quiz_review_card(uuid, uuid, bigint) FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT EXECUTE ON FUNCTION public.flashcard_review_queue(uuid), study_private.add_quiz_review_card(uuid, uuid, bigint),
    public.add_quiz_review_card(uuid, uuid, bigint) TO authenticated;

COMMIT;
