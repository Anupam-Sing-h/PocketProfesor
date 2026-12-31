BEGIN;
DO $guard$
BEGIN
    IF current_setting('pp0.disposable', true) IS DISTINCT FROM 'on'
       OR current_setting('listen_addresses') <> '' THEN
        RAISE EXCEPTION 'Requires isolated Phase 0 cluster with TCP disabled';
    END IF;
END
$guard$;

ALTER TABLE public.chat_history ADD COLUMN request_id uuid,
    ADD UNIQUE (content_id, session_id, request_id, role);
CREATE INDEX chat_recent ON public.chat_history
    (content_id, session_id, created_at DESC, request_id DESC, role, id DESC);
COMMIT;
