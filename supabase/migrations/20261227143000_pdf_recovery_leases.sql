BEGIN;

-- These functions are reachable only through the application meter connection.
-- The initial work row, upload debit and PDF job commit in one transaction.
CREATE FUNCTION study_usage.open_pdf_import(
    p_owner text, p_request text, p_fingerprint text, p_lease text, p_create boolean
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    reservation study_usage.work%ROWTYPE;
    lesson uuid;
    result jsonb;
BEGIN
    SELECT * INTO reservation FROM study_usage.work
    WHERE owner = p_owner AND path = '/process-pdf' AND request_id = p_request
    FOR UPDATE;
    IF NOT FOUND OR p_fingerprint IS NULL OR reservation.fingerprint IS DISTINCT FROM p_fingerprint
        OR (p_lease IS NULL AND (NOT reservation.completed OR p_create))
        OR (p_lease IS NOT NULL AND (reservation.completed OR reservation.lease IS DISTINCT FROM p_lease
            OR reservation.expires_at <= extract(epoch FROM clock_timestamp()))) THEN
        RETURN NULL;
    END IF;

    IF p_create THEN
        INSERT INTO public.contents(owner_id, title, source_type, raw_text)
        VALUES (p_owner::uuid, 'Processing PDF...', 'pdf', '') RETURNING id INTO lesson;
        INSERT INTO public.ingestion_jobs(owner_id, content_id, request_id, pdf_fingerprint)
        VALUES (p_owner::uuid, lesson, p_request::uuid, p_fingerprint);
        RETURN jsonb_build_object('content_id', lesson, 'title', 'Processing PDF...', 'status', 'processing');
    END IF;

    SELECT jsonb_build_object('content_id', c.id, 'title', c.title, 'status', c.status) INTO result
    FROM public.ingestion_jobs AS j
    JOIN public.contents AS c ON c.owner_id = j.owner_id AND c.id = j.content_id
    WHERE j.owner_id = p_owner::uuid AND j.request_id = p_request::uuid
        AND j.pdf_fingerprint = p_fingerprint AND c.source_type = 'pdf';
    RETURN result;
END $$;

-- The work lock serializes each PDF write with lease replacement. A lesson
-- deleted before this operation cannot be recreated by a retry.
CREATE FUNCTION study_usage.write_pdf_checkpoint(
    p_owner text, p_request text, p_lease text, p_action text, p_payload jsonb
) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    reservation study_usage.work%ROWTYPE;
    lesson uuid;
    batch_start integer;
    chunk_count integer;
BEGIN
    SELECT * INTO reservation FROM study_usage.work
    WHERE owner = p_owner AND path = '/process-pdf' AND request_id = p_request
    FOR UPDATE;
    IF NOT FOUND OR reservation.completed OR p_lease IS NULL OR reservation.lease IS DISTINCT FROM p_lease
        OR reservation.expires_at <= extract(epoch FROM clock_timestamp()) THEN
        RETURN 'lease_lost';
    END IF;

    SELECT c.id INTO lesson FROM public.ingestion_jobs AS j
    JOIN public.contents AS c ON c.owner_id = j.owner_id AND c.id = j.content_id
    WHERE j.owner_id = p_owner::uuid AND j.request_id = p_request::uuid
        AND j.pdf_fingerprint = reservation.fingerprint AND c.source_type = 'pdf' AND c.status <> 'ready'
    FOR UPDATE OF c;
    IF NOT FOUND THEN
        RETURN 'conflict';
    END IF;
    IF reservation.expires_at <= extract(epoch FROM clock_timestamp()) THEN
        RETURN 'lease_lost';
    END IF;

    CASE p_action
        WHEN 'metadata' THEN
            UPDATE public.contents SET title = p_payload->>'title', raw_text = p_payload->>'raw_text',
                page_count = (p_payload->>'page_count')::integer, status = 'processing'
            WHERE owner_id = p_owner::uuid AND id = lesson;
        WHEN 'batch' THEN
            batch_start := (p_payload->>'first_chunk')::integer;
            IF jsonb_typeof(p_payload->'chunks') IS DISTINCT FROM 'array' OR NOT EXISTS (
                SELECT FROM study_usage.pdf_batch_attempts AS a
                WHERE a.owner = p_owner AND a.path = '/process-pdf' AND a.request_id = p_request
                    AND a.first_chunk = batch_start
            ) THEN
                RETURN 'conflict';
            END IF;
            chunk_count := jsonb_array_length(p_payload->'chunks');
            IF chunk_count NOT BETWEEN 1 AND 20 OR NOT EXISTS (
                SELECT FROM jsonb_to_recordset(p_payload->'chunks') AS r(chunk_index integer, embedding jsonb)
                HAVING count(DISTINCT r.chunk_index) = chunk_count AND count(r.embedding) = chunk_count
                    AND min(r.chunk_index) = batch_start AND max(r.chunk_index) = batch_start + chunk_count - 1
            ) THEN
                RETURN 'conflict';
            END IF;
            INSERT INTO public.chunks(owner_id, content_id, chunk_index, chunk_text, metadata, embedding)
            SELECT p_owner::uuid, lesson, r.chunk_index, r.chunk_text, r.metadata,
                r.embedding::text::extensions.vector(768)
            FROM jsonb_to_recordset(p_payload->'chunks')
                AS r(chunk_index integer, chunk_text text, metadata jsonb, embedding jsonb);
        WHEN 'publish' THEN
            chunk_count := (p_payload->>'chunk_count')::integer;
            IF chunk_count IS NULL OR chunk_count < 1 OR NOT EXISTS (
                SELECT FROM public.chunks AS c WHERE c.owner_id = p_owner::uuid AND c.content_id = lesson
                HAVING count(*) = chunk_count AND count(c.embedding) = chunk_count
                    AND min(c.chunk_index) = 0 AND max(c.chunk_index) = chunk_count - 1
            ) THEN
                RETURN 'conflict';
            END IF;
            UPDATE public.contents SET status = 'ready' WHERE owner_id = p_owner::uuid AND id = lesson;
            UPDATE study_usage.work SET completed = true, expires_at = 0
            WHERE owner = p_owner AND path = '/process-pdf' AND request_id = p_request;
        WHEN 'fail' THEN
            UPDATE public.contents SET status = 'error' WHERE owner_id = p_owner::uuid AND id = lesson;
        ELSE
            RETURN 'conflict';
    END CASE;
    RETURN 'ok';
END $$;

REVOKE ALL ON FUNCTION study_usage.open_pdf_import(text, text, text, text, boolean),
    study_usage.write_pdf_checkpoint(text, text, text, text, jsonb) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION study_usage.open_pdf_import(text, text, text, text, boolean),
    study_usage.write_pdf_checkpoint(text, text, text, text, jsonb) TO study_meter;

-- Tracked PDFs use the fenced path. Owners may still read and delete the lesson.
-- Drain old PDF workers before enabling this migration.
REVOKE EXECUTE ON FUNCTION public.start_pdf_ingestion(uuid, text), public.publish_pdf_ingestion(uuid, integer),
    study_private.start_pdf_ingestion(uuid, text), study_private.publish_pdf_ingestion(uuid, integer)
    FROM authenticated;

CREATE POLICY pdf_checkpoint_content_update ON public.contents AS RESTRICTIVE
    FOR UPDATE TO authenticated USING (NOT EXISTS (
        SELECT FROM public.ingestion_jobs AS j WHERE j.owner_id = contents.owner_id
            AND j.content_id = contents.id AND j.pdf_fingerprint IS NOT NULL
    ));
CREATE POLICY pdf_checkpoint_chunk_insert ON public.chunks AS RESTRICTIVE
    FOR INSERT TO authenticated WITH CHECK (NOT EXISTS (
        SELECT FROM public.ingestion_jobs AS j WHERE j.owner_id = chunks.owner_id
            AND j.content_id = chunks.content_id AND j.pdf_fingerprint IS NOT NULL
    ));
CREATE POLICY pdf_checkpoint_chunk_delete ON public.chunks AS RESTRICTIVE
    FOR DELETE TO authenticated USING (NOT EXISTS (
        SELECT FROM public.ingestion_jobs AS j WHERE j.owner_id = chunks.owner_id
            AND j.content_id = chunks.content_id AND j.pdf_fingerprint IS NOT NULL
    ));

COMMIT;
