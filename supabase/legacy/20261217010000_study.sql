BEGIN;
DO $$
BEGIN
    IF current_setting('pp0.disposable', true) IS DISTINCT FROM 'on'
       OR current_setting('listen_addresses') <> '' THEN
        RAISE EXCEPTION 'Requires isolated Phase 0 cluster with TCP disabled';
    END IF;
END $$;

SET LOCAL search_path = pg_catalog, public;

CREATE TABLE public.study_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL REFERENCES contents ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('flashcards','quiz')),
    request_id uuid NOT NULL DEFAULT gen_random_uuid(),
    active boolean NOT NULL DEFAULT true,
    UNIQUE (content_id, kind, request_id)
);
CREATE UNIQUE INDEX one_active_set ON study_versions(content_id, kind) WHERE active;

INSERT INTO study_versions(content_id, kind)
SELECT DISTINCT content_id, 'flashcards' FROM flashcards
UNION ALL SELECT DISTINCT content_id, 'quiz' FROM quizzes;

ALTER TABLE flashcards ADD COLUMN version_id uuid REFERENCES study_versions ON DELETE CASCADE;
ALTER TABLE quizzes ADD COLUMN version_id uuid REFERENCES study_versions ON DELETE CASCADE;

UPDATE flashcards f SET version_id = v.id
FROM study_versions v WHERE v.content_id = f.content_id AND v.kind = 'flashcards';
UPDATE quizzes q SET version_id = v.id
FROM study_versions v WHERE v.content_id = q.content_id AND v.kind = 'quiz';
UPDATE quizzes q SET correct_answer = coalesce((
    SELECT opt FROM jsonb_array_elements_text(q.options) opt
    WHERE starts_with(opt, q.correct_answer || '. ')
), q.options ->> (ascii(q.correct_answer) - ascii('A')))
WHERE correct_answer IN ('A','B','C','D') AND NOT options ? correct_answer
    AND jsonb_array_length(q.options) = 4;

ALTER TABLE flashcards ALTER COLUMN version_id SET NOT NULL, ADD UNIQUE(version_id, order_index);
ALTER TABLE quizzes ALTER COLUMN version_id SET NOT NULL, ADD UNIQUE(version_id, order_index);

CREATE TABLE public.quiz_attempts (
    version_id uuid NOT NULL REFERENCES study_versions ON DELETE CASCADE,
    request_id uuid NOT NULL,
    answers jsonb NOT NULL,
    result jsonb NOT NULL,
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    UNIQUE (version_id, request_id)
);
CREATE INDEX attempts_latest ON quiz_attempts(version_id, id DESC);

CREATE TABLE public.legacy_progress (LIKE study_progress INCLUDING ALL);
ALTER TABLE legacy_progress ADD FOREIGN KEY(content_id) REFERENCES contents ON DELETE CASCADE;
INSERT INTO legacy_progress SELECT * FROM study_progress;
UPDATE study_progress SET flashcards_reviewed = 0, quiz_attempts = 0, quiz_score = 0, last_studied = NULL;

CREATE FUNCTION public.activate_study_set(
    p_content_id uuid, p_kind text, p_request_id uuid, p_items jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    version uuid;
BEGIN
    PERFORM 1 FROM contents WHERE id = p_content_id AND status = 'ready' FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Content unavailable'; END IF;

    IF EXISTS (SELECT FROM study_versions
               WHERE content_id = p_content_id AND kind = p_kind AND request_id = p_request_id) THEN
        RETURN (SELECT id FROM study_versions
                WHERE content_id = p_content_id AND kind = p_kind AND active);
    END IF;

    IF p_items IS NULL OR jsonb_array_length(p_items) = 0 THEN
        RAISE EXCEPTION 'Empty study set';
    END IF;
    UPDATE study_versions SET active = false
    WHERE content_id = p_content_id AND kind = p_kind AND active;
    INSERT INTO study_versions (content_id, kind, request_id)
    VALUES (p_content_id, p_kind, p_request_id) RETURNING id INTO version;

    IF p_kind = 'quiz' THEN
        INSERT INTO quizzes(content_id, version_id, order_index, question, options, correct_answer, explanation)
        SELECT p_content_id, version, pos-1, item->>'question', item->'options',
               item->>'correct_answer', item->>'explanation'
        FROM jsonb_array_elements(p_items) WITH ORDINALITY AS t(item,pos);
    ELSE
        INSERT INTO flashcards(content_id, version_id, order_index, front, back, difficulty)
        SELECT p_content_id, version, pos-1, item->>'front', item->>'back', item->>'difficulty'
        FROM jsonb_array_elements(p_items) WITH ORDINALITY AS t(item,pos);
    END IF;
    RETURN version;
END $$;

CREATE FUNCTION public.grade_quiz(
    p_content_id uuid, p_version_id uuid, p_request_id uuid, p_answers jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    previous quiz_attempts;
    grade jsonb;
BEGIN
    PERFORM 1 FROM study_versions
    WHERE id = p_version_id AND kind = 'quiz' AND content_id = p_content_id FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"error": "missing"}'; END IF;
    SELECT * INTO previous FROM quiz_attempts
    WHERE version_id = p_version_id AND request_id = p_request_id;
    IF FOUND THEN
        IF previous.answers <> p_answers THEN RETURN '{"error":"conflict"}'; END IF;
        RETURN previous.result;
    END IF;

    SELECT jsonb_build_object(
        'score', count(*) FILTER (WHERE correct),
        'total', count(*),
        'percentage', round(100.0 * count(*) FILTER (WHERE correct) / count(*), 1),
        'results', jsonb_agg(jsonb_build_object(
            'question_id', id, 'correct', correct, 'selected_answer', selected,
            'correct_answer', correct_answer, 'explanation', explanation
        ) ORDER BY order_index)
    ) INTO grade
    FROM (
        SELECT *, p_answers->>id::text AS selected, p_answers->>id::text = correct_answer AS correct
        FROM quizzes WHERE version_id = p_version_id
    ) q
    HAVING count(*) > 0 AND count(*) = (SELECT count(*) FROM jsonb_object_keys(p_answers))
       AND bool_and(selected IS NOT NULL AND options ? selected);
    IF grade IS NULL THEN RETURN '{"error":"invalid"}'; END IF;

    INSERT INTO quiz_attempts(version_id,request_id,answers,result)
    VALUES (p_version_id,p_request_id,p_answers,grade);
    INSERT INTO study_progress(content_id,quiz_attempts,quiz_score)
    VALUES (p_content_id,1,(grade->>'percentage')::float)
    ON CONFLICT (content_id) DO UPDATE
    SET quiz_attempts = study_progress.quiz_attempts + 1,
        quiz_score = greatest(study_progress.quiz_score, excluded.quiz_score),
        last_studied = now();
    RETURN grade;
END $$;

CREATE FUNCTION public.review_flashcard(p_content_id uuid) RETURNS integer
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
    INSERT INTO study_progress(content_id,flashcards_reviewed)
    VALUES (p_content_id,1)
    ON CONFLICT (content_id) DO UPDATE
    SET flashcards_reviewed = study_progress.flashcards_reviewed + 1, last_studied = now()
    RETURNING flashcards_reviewed;
$$;

REVOKE ALL ON study_versions, flashcards, quizzes, quiz_attempts, legacy_progress, study_progress
    FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON study_versions, flashcards, quizzes, quiz_attempts, study_progress TO service_role;
REVOKE ALL ON FUNCTION activate_study_set(uuid,text,uuid,jsonb), grade_quiz(uuid,uuid,uuid,jsonb),
    review_flashcard(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION activate_study_set(uuid,text,uuid,jsonb), grade_quiz(uuid,uuid,uuid,jsonb),
    review_flashcard(uuid) TO service_role;
COMMIT;
