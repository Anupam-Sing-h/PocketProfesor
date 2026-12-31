BEGIN;

ALTER TABLE public.ingestion_jobs ADD COLUMN pdf_fingerprint text
    CHECK (pdf_fingerprint ~ '^[0-9a-f]{64}$');

CREATE TABLE study_usage.pdf_batch_attempts (
    owner text NOT NULL,
    path text NOT NULL CHECK (path = '/process-pdf'),
    request_id text NOT NULL,
    first_chunk integer NOT NULL CHECK (first_chunk >= 0),
    PRIMARY KEY (owner, path, request_id, first_chunk),
    FOREIGN KEY (owner, path, request_id) REFERENCES study_usage.work(owner, path, request_id)
);
ALTER TABLE study_usage.pdf_batch_attempts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON study_usage.pdf_batch_attempts FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT ON study_usage.pdf_batch_attempts TO study_meter;
CREATE POLICY pdf_batch_read ON study_usage.pdf_batch_attempts FOR SELECT TO study_meter USING (true);
CREATE POLICY pdf_batch_record ON study_usage.pdf_batch_attempts FOR INSERT TO study_meter WITH CHECK (true);

CREATE FUNCTION study_private.start_pdf_ingestion(p_request_id uuid, p_fingerprint text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller uuid := study_private.owner_uid();
    lesson uuid;
BEGIN
    IF caller IS NULL OR p_request_id IS NULL OR p_fingerprint IS NULL
        OR p_fingerprint !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'Invalid PDF ingestion request';
    END IF;
    INSERT INTO public.contents(owner_id, title, source_type, raw_text)
        VALUES (caller, 'Processing PDF...', 'pdf', '') RETURNING id INTO lesson;
    INSERT INTO public.ingestion_jobs(owner_id, content_id, request_id, pdf_fingerprint)
        VALUES (caller, lesson, p_request_id, p_fingerprint);
    RETURN lesson;
END $$;

CREATE FUNCTION study_private.publish_pdf_ingestion(p_content_id uuid, p_chunk_count integer)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    caller uuid := study_private.owner_uid();
BEGIN
    PERFORM 1 FROM public.contents
        WHERE owner_id = caller AND id = p_content_id AND source_type = 'pdf' FOR UPDATE;
    IF NOT FOUND OR p_chunk_count IS NULL OR p_chunk_count < 1 OR NOT EXISTS (
        SELECT FROM public.ingestion_jobs
        WHERE owner_id = caller AND content_id = p_content_id AND pdf_fingerprint IS NOT NULL
    ) THEN
        RETURN false;
    END IF;
    -- The existing unique owner/content/index key makes this an exact set check.
    IF NOT EXISTS (
        SELECT FROM public.chunks WHERE owner_id = caller AND content_id = p_content_id
        HAVING count(*) = p_chunk_count AND count(embedding) = p_chunk_count
           AND min(chunk_index) = 0 AND max(chunk_index) = p_chunk_count - 1
    ) THEN
        RETURN false;
    END IF;
    UPDATE public.contents SET status = 'ready' WHERE owner_id = caller AND id = p_content_id;
    RETURN true;
END $$;

CREATE FUNCTION public.start_pdf_ingestion(p_request_id uuid, p_fingerprint text)
RETURNS uuid LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.start_pdf_ingestion(p_request_id, p_fingerprint);
$$;

CREATE FUNCTION public.publish_pdf_ingestion(p_content_id uuid, p_chunk_count integer)
RETURNS boolean LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
    SELECT study_private.publish_pdf_ingestion(p_content_id, p_chunk_count);
$$;

REVOKE ALL ON FUNCTION public.start_pdf_ingestion(uuid, text), public.publish_pdf_ingestion(uuid, integer),
    study_private.start_pdf_ingestion(uuid, text), study_private.publish_pdf_ingestion(uuid, integer)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.start_pdf_ingestion(uuid, text), public.publish_pdf_ingestion(uuid, integer),
    study_private.start_pdf_ingestion(uuid, text), study_private.publish_pdf_ingestion(uuid, integer)
    TO authenticated;

COMMIT;
