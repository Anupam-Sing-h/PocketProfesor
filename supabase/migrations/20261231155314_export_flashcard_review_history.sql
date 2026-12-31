BEGIN;

CREATE FUNCTION public.export_flashcard_review_history()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    SELECT jsonb_build_object(
        'schema_version', 1,
        'exported_at', statement_timestamp(),
        'review_events', coalesce((
            SELECT jsonb_agg(jsonb_build_object(
                'content_id', content_id,
                'stable_card_id', stable_card_id::text,
                'version_id', version_id,
                'request_id', request_id,
                'rating', rating,
                'reviewed_at', reviewed_at,
                'due_at', due_at,
                'interval_days', interval_days,
                'scheduler_version', scheduler_version
            ) ORDER BY reviewed_at, request_id)
            FROM public.flashcard_review_events
            WHERE owner_id = (SELECT study_private.owner_uid())
        ), '[]'::jsonb),
        'schedules', coalesce((
            SELECT jsonb_agg(jsonb_build_object(
                'content_id', content_id,
                'stable_card_id', stable_card_id::text,
                'interval_days', interval_days,
                'due_at', due_at
            ) ORDER BY content_id, stable_card_id)
            FROM public.flashcard_review_state
            WHERE owner_id = (SELECT study_private.owner_uid())
        ), '[]'::jsonb)
    );
$$;

REVOKE ALL ON FUNCTION public.export_flashcard_review_history()
    FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT EXECUTE ON FUNCTION public.export_flashcard_review_history() TO authenticated;

COMMIT;
