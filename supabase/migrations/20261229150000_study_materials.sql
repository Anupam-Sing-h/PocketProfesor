BEGIN;

CREATE TABLE public.study_materials (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id uuid NOT NULL,
    content_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('notes', 'schedule', 'mind-map', 'knowledge-graph')),
    request_id uuid NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object' AND octet_length(payload::text) <= 65536),
    FOREIGN KEY (owner_id, content_id) REFERENCES public.contents(owner_id, id) ON DELETE CASCADE,
    UNIQUE (owner_id, content_id, kind, request_id)
);
CREATE INDEX study_materials_latest ON public.study_materials(owner_id, content_id, kind, id DESC);
ALTER TABLE public.study_materials ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.study_materials FROM PUBLIC, anon, authenticated, service_role, study_meter;
REVOKE ALL ON SEQUENCE public.study_materials_id_seq FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT SELECT ON public.study_materials TO authenticated;
CREATE POLICY owner_select ON public.study_materials FOR SELECT TO authenticated
    USING (owner_id = (SELECT study_private.owner_uid()));

CREATE FUNCTION public.study_material_passages(p_content_id uuid)
RETURNS TABLE (id uuid, chunk_index integer, excerpt text, total_passages bigint, shortened boolean)
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = '' AS $$
    WITH passages AS (
        SELECT c.id, c.chunk_index, c.chunk_text, row_number() OVER (ORDER BY c.chunk_index) AS position,
               count(*) OVER () AS total
        FROM public.chunks c JOIN public.contents d ON (d.owner_id, d.id) = (c.owner_id, c.content_id)
        WHERE c.content_id = p_content_id AND c.owner_id = (SELECT study_private.owner_uid())
          AND d.status = 'ready' AND btrim(c.chunk_text) <> ''
    )
    SELECT p.id, p.chunk_index, left(p.chunk_text, 1200), p.total, length(p.chunk_text) > 1200
    FROM passages p
    WHERE p.total <= 12 OR p.position IN (
        SELECT 1 + n * (p.total - 1) / 11 FROM generate_series(0, 11) n
    )
    ORDER BY p.chunk_index;
$$;

CREATE FUNCTION study_usage.publish_study_material(
    p_owner uuid, p_content uuid, p_kind text, p_request uuid, p_lease text, p_payload jsonb, p_sources uuid[]
) RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    saved_id bigint;
BEGIN
    IF NOT EXISTS (SELECT FROM study_usage.work
        WHERE (owner, path, request_id) = (p_owner::text, '/generate-study-material', p_request::text)
          AND lease = p_lease AND expires_at > extract(epoch FROM clock_timestamp())) THEN
        RETURN NULL;
    END IF;
    PERFORM 1 FROM public.contents WHERE (owner_id, id) = (p_owner, p_content) AND status = 'ready' FOR UPDATE;
    IF NOT FOUND OR cardinality(p_sources) IS NULL OR cardinality(p_sources) = 0 OR EXISTS (
        SELECT FROM unnest(p_sources) AS source(id) WHERE NOT EXISTS (
            SELECT FROM public.chunks c WHERE (c.owner_id, c.content_id, c.id) = (p_owner, p_content, source.id)
        )
    ) THEN
        RETURN NULL;
    END IF;
    INSERT INTO public.study_materials (owner_id, content_id, kind, request_id, payload)
    VALUES (p_owner, p_content, p_kind, p_request, p_payload)
    ON CONFLICT (owner_id, content_id, kind, request_id) DO NOTHING RETURNING id INTO saved_id;
    IF saved_id IS NULL THEN
        SELECT id INTO saved_id FROM public.study_materials
        WHERE (owner_id, content_id, kind, request_id) = (p_owner, p_content, p_kind, p_request);
    END IF;
    UPDATE study_usage.work SET completed = true
    WHERE (owner, path, request_id) = (p_owner::text, '/generate-study-material', p_request::text);
    RETURN saved_id;
END $$;

REVOKE ALL ON FUNCTION public.study_material_passages(uuid) FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT EXECUTE ON FUNCTION public.study_material_passages(uuid) TO authenticated;
REVOKE ALL ON FUNCTION study_usage.publish_study_material(uuid, uuid, text, uuid, text, jsonb, uuid[])
    FROM PUBLIC, anon, authenticated, service_role, study_meter;
GRANT EXECUTE ON FUNCTION study_usage.publish_study_material(uuid, uuid, text, uuid, text, jsonb, uuid[])
    TO study_meter;

COMMIT;
