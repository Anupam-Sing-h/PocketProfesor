BEGIN;

-- The first saved instance supplies the stable ID for an exact front/back pair in a lesson.
ALTER TABLE public.flashcards ADD COLUMN stable_card_id bigint;
WITH identities AS (
    SELECT id, min(id) OVER (PARTITION BY owner_id, content_id, front COLLATE "C", back COLLATE "C") AS stable_id
    FROM public.flashcards
)
UPDATE public.flashcards AS card SET stable_card_id = identities.stable_id
FROM identities WHERE card.id = identities.id;

ALTER TABLE public.flashcards ALTER COLUMN stable_card_id SET NOT NULL,
    ADD UNIQUE (owner_id, content_id, version_id, stable_card_id);

CREATE FUNCTION study_private.assign_flashcard_identity()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    -- activate_study_set holds the parent lesson lock while inserting the new deck.
    SELECT coalesce(min(c.stable_card_id), NEW.id) INTO NEW.stable_card_id
    FROM public.flashcards AS c
    WHERE (c.owner_id, c.content_id) = (NEW.owner_id, NEW.content_id)
      AND c.front COLLATE "C" = NEW.front COLLATE "C" AND c.back COLLATE "C" = NEW.back COLLATE "C";
    RETURN NEW;
END $$;

CREATE TRIGGER assign_flashcard_identity BEFORE INSERT ON public.flashcards
FOR EACH ROW EXECUTE FUNCTION study_private.assign_flashcard_identity();

CREATE TABLE public.flashcard_review_events (
    owner_id uuid NOT NULL,
    request_id uuid NOT NULL,
    content_id uuid NOT NULL,
    stable_card_id bigint NOT NULL,
    version_id uuid NOT NULL,
    rating text NOT NULL CHECK (rating IN ('again', 'hard', 'good', 'easy')),
    reviewed_at timestamptz NOT NULL,
    due_at timestamptz NOT NULL CHECK (due_at > reviewed_at),
    interval_days integer NOT NULL CHECK (interval_days BETWEEN 0 AND 365),
    scheduler_version text NOT NULL,
    PRIMARY KEY (owner_id, request_id),
    FOREIGN KEY (owner_id, content_id, version_id, stable_card_id)
        REFERENCES public.flashcards(owner_id, content_id, version_id, stable_card_id) ON DELETE CASCADE
);
CREATE INDEX flashcard_review_events_card ON public.flashcard_review_events
    (owner_id, content_id, version_id, stable_card_id, reviewed_at);

CREATE TABLE public.flashcard_review_state (
    owner_id uuid NOT NULL,
    content_id uuid NOT NULL,
    stable_card_id bigint NOT NULL,
    interval_days integer NOT NULL CHECK (interval_days BETWEEN 0 AND 365),
    due_at timestamptz NOT NULL,
    PRIMARY KEY (owner_id, content_id, stable_card_id),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE
);

ALTER TABLE public.flashcard_review_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.flashcard_review_state ENABLE ROW LEVEL SECURITY;
CREATE POLICY owner_select ON public.flashcard_review_events FOR SELECT TO authenticated
    USING (owner_id = (SELECT study_private.owner_uid()));
CREATE POLICY owner_select ON public.flashcard_review_state FOR SELECT TO authenticated
    USING (owner_id = (SELECT study_private.owner_uid()));

CREATE VIEW public.active_flashcard_reviews WITH (security_invoker = true) AS
SELECT c.owner_id, c.content_id, c.version_id, c.stable_card_id, s.due_at
FROM public.flashcards AS c
JOIN public.study_versions AS v
  ON (v.owner_id, v.content_id, v.id, v.kind) = (c.owner_id, c.content_id, c.version_id, c.kind)
JOIN public.contents AS lesson ON (lesson.owner_id, lesson.id) = (c.owner_id, c.content_id)
LEFT JOIN public.flashcard_review_state AS s
  ON (s.owner_id, s.content_id, s.stable_card_id) = (c.owner_id, c.content_id, c.stable_card_id)
WHERE v.active AND lesson.status = 'ready';

REVOKE ALL ON public.flashcard_review_events, public.flashcard_review_state, public.active_flashcard_reviews
    FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT SELECT ON public.flashcard_review_events, public.flashcard_review_state, public.active_flashcard_reviews
    TO authenticated;

CREATE FUNCTION study_private.simple_interval_v1(p_rating text, p_interval_days integer, p_now timestamptz)
RETURNS TABLE (interval_days integer, due_at timestamptz)
LANGUAGE sql IMMUTABLE STRICT SET search_path = '' AS $$
    WITH next_interval AS (
        SELECT least(365, CASE p_rating
            WHEN 'again' THEN 0
            WHEN 'hard' THEN greatest(1, (p_interval_days * 6 + 4) / 5)
            WHEN 'good' THEN greatest(2, p_interval_days * 2)
            WHEN 'easy' THEN greatest(4, p_interval_days * 3)
        END) AS days
    )
    SELECT days, p_now + make_interval(hours => days * 24, mins => CASE WHEN days = 0 THEN 10 ELSE 0 END)
    FROM next_interval;
$$;

CREATE FUNCTION study_private.record_flashcard_review(
    p_content_id uuid, p_stable_card_id bigint, p_version_id uuid, p_request_id uuid, p_rating text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller_id uuid := study_private.owner_uid();
    saved public.flashcard_review_events;
    prior_days integer;
    reviewed_at timestamptz;
    next_schedule record;
BEGIN
    IF caller_id IS NULL THEN RETURN '{"error":"missing"}'; END IF;
    IF p_content_id IS NULL OR p_stable_card_id IS NULL OR p_version_id IS NULL OR p_request_id IS NULL
        OR p_rating IS NULL OR p_rating NOT IN ('again', 'hard', 'good', 'easy') THEN
        RAISE EXCEPTION 'Invalid review request' USING ERRCODE = '22023';
    END IF;

    -- Serialize account-wide request IDs, even if two requests name different lessons.
    PERFORM pg_advisory_xact_lock(hashtextextended(caller_id::text, 631060));
    SELECT * INTO saved FROM public.flashcard_review_events
    WHERE owner_id = caller_id AND request_id = p_request_id;
    IF FOUND THEN
        IF (saved.content_id, saved.stable_card_id, saved.version_id, saved.rating)
            <> (p_content_id, p_stable_card_id, p_version_id, p_rating) THEN
            RETURN '{"error":"conflict"}';
        END IF;
        RETURN to_jsonb(saved) - 'owner_id' - 'interval_days';
    END IF;

    -- Regeneration takes the same lesson lock. Read the active version after obtaining it.
    PERFORM 1 FROM public.contents
    WHERE owner_id = caller_id AND id = p_content_id AND status = 'ready' FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"error":"missing"}'; END IF;
    IF NOT EXISTS (SELECT FROM public.flashcards AS c
        WHERE (c.owner_id, c.content_id, c.version_id, c.stable_card_id)
            = (caller_id, p_content_id, p_version_id, p_stable_card_id)) THEN
        RETURN '{"error":"missing"}';
    END IF;
    IF NOT EXISTS (SELECT FROM public.study_versions AS v
        WHERE (v.owner_id, v.content_id, v.id) = (caller_id, p_content_id, p_version_id) AND v.active) THEN
        RETURN '{"error":"stale"}';
    END IF;

    SELECT interval_days INTO prior_days FROM public.flashcard_review_state
    WHERE (owner_id, content_id, stable_card_id) = (caller_id, p_content_id, p_stable_card_id);
    reviewed_at := clock_timestamp();
    SELECT * INTO next_schedule FROM study_private.simple_interval_v1(p_rating, coalesce(prior_days, 0), reviewed_at);

    INSERT INTO public.flashcard_review_events
        (owner_id, content_id, stable_card_id, version_id, request_id, rating, reviewed_at, due_at, interval_days,
         scheduler_version)
    VALUES (caller_id, p_content_id, p_stable_card_id, p_version_id, p_request_id, p_rating, reviewed_at,
            next_schedule.due_at, next_schedule.interval_days, 'simple-interval-v1')
    RETURNING * INTO saved;

    INSERT INTO public.flashcard_review_state (owner_id, content_id, stable_card_id, due_at, interval_days)
    VALUES (caller_id, p_content_id, p_stable_card_id, next_schedule.due_at, next_schedule.interval_days)
    ON CONFLICT (owner_id, content_id, stable_card_id) DO UPDATE
    SET due_at = excluded.due_at, interval_days = excluded.interval_days;
    RETURN to_jsonb(saved) - 'owner_id' - 'interval_days';
END $$;

CREATE FUNCTION public.record_flashcard_review(
    p_content_id uuid, p_stable_card_id bigint, p_version_id uuid, p_request_id uuid, p_rating text
) RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.record_flashcard_review(p_content_id, p_stable_card_id, p_version_id, p_request_id, p_rating);
$$;

REVOKE ALL ON FUNCTION study_private.assign_flashcard_identity(), study_private.simple_interval_v1(text, integer, timestamptz),
    study_private.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    public.record_flashcard_review(uuid, bigint, uuid, uuid, text)
    FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT EXECUTE ON FUNCTION study_private.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    public.record_flashcard_review(uuid, bigint, uuid, uuid, text) TO authenticated;

COMMIT;
