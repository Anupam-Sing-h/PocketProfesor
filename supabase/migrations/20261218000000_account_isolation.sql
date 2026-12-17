BEGIN;

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE SCHEMA study_private;
REVOKE ALL ON SCHEMA study_private FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT USAGE ON SCHEMA extensions, study_private TO authenticated;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, anon, authenticated;

CREATE FUNCTION study_private.owner_uid()
RETURNS uuid LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    SELECT auth.uid() WHERE coalesce(auth.jwt()->>'is_anonymous', 'false') = 'false';
$$;
REVOKE ALL ON FUNCTION study_private.owner_uid() FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION study_private.owner_uid() TO authenticated;

CREATE TABLE public.contents (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    title text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('youtube', 'pdf')),
    source_url text,
    raw_text text NOT NULL,
    status text NOT NULL DEFAULT 'processing' CHECK (status IN ('processing', 'ready', 'error')),
    thumbnail_url text,
    page_count integer,
    duration text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id)
);
CREATE INDEX contents_recent ON public.contents(owner_id, created_at DESC);

CREATE TABLE public.chunks (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    chunk_text text NOT NULL,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    embedding extensions.vector(768),
    metadata jsonb DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id),
    UNIQUE (owner_id, content_id, chunk_index),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE
);

CREATE TABLE public.study_versions (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('flashcards', 'quiz')),
    request_id uuid NOT NULL DEFAULT gen_random_uuid(),
    active boolean NOT NULL DEFAULT true,
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, content_id, id, kind),
    UNIQUE (owner_id, content_id, kind, request_id)
);
CREATE UNIQUE INDEX one_active_set ON public.study_versions(owner_id, content_id, kind) WHERE active;

CREATE TABLE public.flashcards (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    content_id uuid NOT NULL,
    version_id uuid NOT NULL,
    kind text GENERATED ALWAYS AS ('flashcards') STORED NOT NULL,
    front text NOT NULL CHECK (front ~ '[^[:space:]]'),
    back text NOT NULL CHECK (back ~ '[^[:space:]]'),
    difficulty text NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    order_index integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (owner_id, content_id, version_id, kind)
        REFERENCES public.study_versions(owner_id, content_id, id, kind) ON DELETE CASCADE,
    UNIQUE (owner_id, content_id, version_id, id),
    UNIQUE (version_id, order_index)
);
CREATE UNIQUE INDEX flashcards_unique_front ON public.flashcards (
    version_id, lower(btrim(regexp_replace(front, '[[:space:]]+', ' ', 'g')))
);

CREATE FUNCTION study_private.valid_quiz_options(options jsonb, correct_answer text)
RETURNS boolean LANGUAGE sql IMMUTABLE STRICT SET search_path = '' AS $$
    SELECT CASE WHEN jsonb_typeof(options) = 'array' THEN
        jsonb_array_length(options) = 4 AND options ? correct_answer AND (
            SELECT count(DISTINCT lower(btrim(regexp_replace(choice #>> '{}', '[[:space:]]+', ' ', 'g')))) = 4
            FROM jsonb_array_elements(options) AS choices(choice)
            WHERE jsonb_typeof(choice) = 'string' AND (choice #>> '{}') ~ '[^[:space:]]'
        ) ELSE false END;
$$;
REVOKE ALL ON FUNCTION study_private.valid_quiz_options(jsonb, text)
    FROM PUBLIC, anon, authenticated, service_role;

CREATE TABLE public.quizzes (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    content_id uuid NOT NULL,
    version_id uuid NOT NULL,
    kind text GENERATED ALWAYS AS ('quiz') STORED NOT NULL,
    question text NOT NULL CHECK (question ~ '[^[:space:]]'),
    options jsonb NOT NULL,
    correct_answer text NOT NULL,
    explanation text NOT NULL CHECK (explanation ~ '[^[:space:]]'),
    order_index integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (study_private.valid_quiz_options(options, correct_answer)),
    FOREIGN KEY (owner_id, content_id, version_id, kind)
        REFERENCES public.study_versions(owner_id, content_id, id, kind) ON DELETE CASCADE,
    UNIQUE (version_id, order_index)
);
CREATE UNIQUE INDEX quizzes_unique_question ON public.quizzes (
    version_id, lower(btrim(regexp_replace(question, '[[:space:]]+', ' ', 'g')))
);

CREATE TABLE public.quiz_attempts (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    content_id uuid NOT NULL,
    version_id uuid NOT NULL,
    kind text GENERATED ALWAYS AS ('quiz') STORED NOT NULL,
    request_id uuid NOT NULL,
    answers jsonb NOT NULL,
    result jsonb NOT NULL,
    FOREIGN KEY (owner_id, content_id, version_id, kind)
        REFERENCES public.study_versions(owner_id, content_id, id, kind) ON DELETE CASCADE,
    UNIQUE (version_id, request_id)
);
CREATE INDEX attempts_latest ON public.quiz_attempts(version_id, id DESC);

CREATE TABLE public.chat_history (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    session_id text NOT NULL,
    request_id uuid,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    message text NOT NULL,
    sources jsonb DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, content_id, session_id, request_id, role)
);
CREATE INDEX chat_recent ON public.chat_history
    (owner_id, content_id, session_id, created_at DESC, request_id DESC, role, id DESC);

CREATE TABLE public.study_progress (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    flashcards_reviewed integer NOT NULL DEFAULT 0,
    quiz_score double precision NOT NULL DEFAULT 0,
    quiz_attempts integer NOT NULL DEFAULT 0,
    last_studied timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, content_id)
);

CREATE TABLE public.ingestion_jobs (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    request_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, request_id)
);
CREATE INDEX ingestion_jobs_content ON public.ingestion_jobs(owner_id, content_id);

CREATE TABLE public.flashcard_reviews (
    owner_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    content_id uuid NOT NULL,
    version_id uuid NOT NULL,
    flashcard_id bigint NOT NULL,
    request_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, id),
    FOREIGN KEY (owner_id, content_id, version_id, flashcard_id)
        REFERENCES public.flashcards(owner_id, content_id, version_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, request_id)
);
CREATE INDEX flashcard_reviews_card ON public.flashcard_reviews(owner_id, content_id, version_id, flashcard_id);

DO $$
DECLARE
    table_name text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'contents', 'chunks', 'study_versions', 'flashcards', 'quizzes', 'quiz_attempts',
        'chat_history', 'study_progress', 'ingestion_jobs', 'flashcard_reviews'
    ] LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', table_name);
        EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC, anon, authenticated, service_role', table_name);
        EXECUTE format(
            'CREATE POLICY owner_select ON public.%I FOR SELECT TO authenticated USING (owner_id = (SELECT study_private.owner_uid()))',
            table_name
        );
    END LOOP;
    FOREACH table_name IN ARRAY ARRAY['contents', 'chunks', 'chat_history'] LOOP
        EXECUTE format(
            'CREATE POLICY owner_insert ON public.%I FOR INSERT TO authenticated WITH CHECK (owner_id = (SELECT study_private.owner_uid()))',
            table_name
        );
        EXECUTE format(
            'CREATE POLICY owner_delete ON public.%I FOR DELETE TO authenticated USING (owner_id = (SELECT study_private.owner_uid()))',
            table_name
        );
    END LOOP;
END $$;

CREATE POLICY owner_update ON public.contents FOR UPDATE TO authenticated
    USING (owner_id = (SELECT study_private.owner_uid()))
    WITH CHECK (owner_id = (SELECT study_private.owner_uid()));
GRANT SELECT, INSERT, DELETE ON public.contents, public.chunks, public.chat_history TO authenticated;
GRANT UPDATE (title, raw_text, status, thumbnail_url, page_count, duration) ON public.contents TO authenticated;
GRANT SELECT ON public.study_versions, public.flashcards, public.quiz_attempts,
    public.study_progress, public.ingestion_jobs, public.flashcard_reviews TO authenticated;
GRANT SELECT (owner_id, id, content_id, version_id, question, options, order_index) ON public.quizzes TO authenticated;
REVOKE ALL ON SEQUENCE public.flashcards_id_seq, public.quizzes_id_seq, public.quiz_attempts_id_seq
    FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION public.match_chunks(
    query_embedding extensions.vector, match_count integer DEFAULT 5, filter_content_id uuid DEFAULT NULL
) RETURNS TABLE (
    id uuid, content_id uuid, chunk_text text, chunk_index integer,
    metadata jsonb, similarity double precision
) LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    SELECT c.id, c.content_id, c.chunk_text, c.chunk_index, c.metadata,
           1 - (c.embedding OPERATOR(extensions.<=>) query_embedding) AS similarity
    FROM public.chunks c
    WHERE c.owner_id = (SELECT study_private.owner_uid()) AND c.embedding IS NOT NULL
      AND (filter_content_id IS NULL OR c.content_id = filter_content_id)
    ORDER BY c.embedding OPERATOR(extensions.<=>) query_embedding
    LIMIT match_count;
$$;

CREATE FUNCTION study_private.activate_study_set(
    p_content_id uuid, p_kind text, p_request_id uuid, p_items jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller_id uuid := study_private.owner_uid();
    version uuid;
BEGIN
    PERFORM 1 FROM public.contents
    WHERE owner_id = caller_id AND id = p_content_id AND status = 'ready' FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Content unavailable'; END IF;

    IF p_kind IS NULL OR p_kind NOT IN ('flashcards', 'quiz') OR p_request_id IS NULL THEN
        RAISE EXCEPTION 'Invalid study set request';
    END IF;
    IF EXISTS (SELECT FROM public.study_versions WHERE owner_id = caller_id
               AND content_id = p_content_id AND kind = p_kind AND request_id = p_request_id) THEN
        RETURN (SELECT id FROM public.study_versions WHERE owner_id = caller_id
                AND content_id = p_content_id AND kind = p_kind AND active);
    END IF;
    IF jsonb_typeof(p_items) IS DISTINCT FROM 'array' OR p_items = '[]' THEN
        RAISE EXCEPTION 'Empty or invalid study set';
    END IF;

    UPDATE public.study_versions SET active = false
    WHERE owner_id = caller_id AND content_id = p_content_id AND kind = p_kind AND active;
    INSERT INTO public.study_versions (owner_id, content_id, kind, request_id)
    VALUES (caller_id, p_content_id, p_kind, p_request_id) RETURNING id INTO version;

    IF p_kind = 'quiz' THEN
        IF EXISTS (SELECT FROM jsonb_array_elements(p_items) AS items(item)
                   WHERE jsonb_typeof(item->'question') IS DISTINCT FROM 'string'
                      OR jsonb_typeof(item->'correct_answer') IS DISTINCT FROM 'string'
                      OR jsonb_typeof(item->'explanation') IS DISTINCT FROM 'string') THEN
            RAISE EXCEPTION 'Invalid quiz item';
        END IF;
        INSERT INTO public.quizzes (
            owner_id, content_id, version_id, order_index, question, options, correct_answer, explanation
        )
        SELECT caller_id, p_content_id, version, pos - 1, item->>'question', item->'options',
               item->>'correct_answer', item->>'explanation'
        FROM jsonb_array_elements(p_items) WITH ORDINALITY AS items(item, pos);
    ELSE
        IF EXISTS (SELECT FROM jsonb_array_elements(p_items) AS items(item)
                   WHERE jsonb_typeof(item->'front') IS DISTINCT FROM 'string'
                      OR jsonb_typeof(item->'back') IS DISTINCT FROM 'string'
                      OR jsonb_typeof(item->'difficulty') IS DISTINCT FROM 'string') THEN
            RAISE EXCEPTION 'Invalid flashcard item';
        END IF;
        INSERT INTO public.flashcards (owner_id, content_id, version_id, order_index, front, back, difficulty)
        SELECT caller_id, p_content_id, version, pos - 1, item->>'front', item->>'back', item->>'difficulty'
        FROM jsonb_array_elements(p_items) WITH ORDINALITY AS items(item, pos);
    END IF;
    RETURN version;
END $$;

CREATE FUNCTION study_private.grade_quiz(
    p_content_id uuid, p_version_id uuid, p_request_id uuid, p_answers jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller_id uuid := study_private.owner_uid();
    previous public.quiz_attempts;
    grade jsonb;
BEGIN
    PERFORM 1 FROM public.contents WHERE owner_id = caller_id AND id = p_content_id FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"error":"missing"}'; END IF;
    PERFORM 1 FROM public.study_versions
    WHERE owner_id = caller_id AND id = p_version_id AND kind = 'quiz' AND content_id = p_content_id;
    IF NOT FOUND THEN RETURN '{"error":"missing"}'; END IF;
    IF p_request_id IS NULL OR jsonb_typeof(p_answers) IS DISTINCT FROM 'object' THEN
        RETURN '{"error":"invalid"}';
    END IF;

    SELECT * INTO previous FROM public.quiz_attempts
    WHERE owner_id = caller_id AND content_id = p_content_id
      AND version_id = p_version_id AND request_id = p_request_id;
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
        SELECT id, correct_answer, explanation, order_index, options,
               p_answers->>id::text AS selected, p_answers->>id::text = correct_answer AS correct
        FROM public.quizzes
        WHERE owner_id = caller_id AND content_id = p_content_id AND version_id = p_version_id
    ) AS questions
    HAVING count(*) > 0 AND count(*) = (SELECT count(*) FROM jsonb_object_keys(p_answers))
       AND bool_and(jsonb_typeof(p_answers->id::text) = 'string' AND selected IS NOT NULL AND options ? selected);
    IF grade IS NULL THEN RETURN '{"error":"invalid"}'; END IF;

    INSERT INTO public.quiz_attempts (owner_id, content_id, version_id, request_id, answers, result)
    VALUES (caller_id, p_content_id, p_version_id, p_request_id, p_answers, grade);
    INSERT INTO public.study_progress (owner_id, content_id, quiz_attempts, quiz_score)
    VALUES (caller_id, p_content_id, 1, (grade->>'percentage')::double precision)
    ON CONFLICT (owner_id, content_id) DO UPDATE
    SET quiz_attempts = study_progress.quiz_attempts + 1,
        quiz_score = greatest(study_progress.quiz_score, excluded.quiz_score),
        last_studied = now();
    RETURN grade;
END $$;

CREATE FUNCTION study_private.review_flashcard(p_content_id uuid)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller_id uuid := study_private.owner_uid();
    review_count integer;
BEGIN
    PERFORM 1 FROM public.contents WHERE owner_id = caller_id AND id = p_content_id FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;

    INSERT INTO public.study_progress (owner_id, content_id, flashcards_reviewed)
    VALUES (caller_id, p_content_id, 1)
    ON CONFLICT (owner_id, content_id) DO UPDATE
    SET flashcards_reviewed = study_progress.flashcards_reviewed + 1, last_studied = now()
    RETURNING flashcards_reviewed INTO review_count;
    RETURN review_count;
END $$;

-- PostgREST exposes the invoker wrappers. The write functions live in the unexposed study_private schema.
CREATE FUNCTION public.activate_study_set(p_content_id uuid, p_kind text, p_request_id uuid, p_items jsonb)
RETURNS uuid LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.activate_study_set(p_content_id, p_kind, p_request_id, p_items);
$$;
CREATE FUNCTION public.grade_quiz(p_content_id uuid, p_version_id uuid, p_request_id uuid, p_answers jsonb)
RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.grade_quiz(p_content_id, p_version_id, p_request_id, p_answers);
$$;
CREATE FUNCTION public.review_flashcard(p_content_id uuid)
RETURNS integer LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.review_flashcard(p_content_id);
$$;

REVOKE ALL ON FUNCTION public.match_chunks(extensions.vector, integer, uuid),
    public.activate_study_set(uuid, text, uuid, jsonb), public.grade_quiz(uuid, uuid, uuid, jsonb),
    public.review_flashcard(uuid), study_private.activate_study_set(uuid, text, uuid, jsonb),
    study_private.grade_quiz(uuid, uuid, uuid, jsonb), study_private.review_flashcard(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.match_chunks(extensions.vector, integer, uuid),
    public.activate_study_set(uuid, text, uuid, jsonb), public.grade_quiz(uuid, uuid, uuid, jsonb),
    public.review_flashcard(uuid), study_private.activate_study_set(uuid, text, uuid, jsonb),
    study_private.grade_quiz(uuid, uuid, uuid, jsonb), study_private.review_flashcard(uuid)
    TO authenticated;

CREATE FUNCTION public.app_ready()
RETURNS boolean LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    SELECT true;
$$;
REVOKE ALL ON FUNCTION public.app_ready() FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.app_ready() TO anon;

INSERT INTO storage.buckets (id, name, public, file_size_limit)
VALUES ('materials', 'materials', false, 20971520);

CREATE POLICY own_material_files ON storage.objects FOR SELECT TO authenticated
    USING (
        bucket_id = 'materials' AND name ~ '^[^/]+/[^/]+/[^/]+$'
        AND split_part(name, '/', 1) = (SELECT study_private.owner_uid())::text
        AND split_part(name, '/', 3) NOT IN ('.', '..')
        AND EXISTS (SELECT FROM public.contents c WHERE c.owner_id = (SELECT study_private.owner_uid())
                    AND c.id::text = split_part(storage.objects.name, '/', 2))
    );

COMMIT;
