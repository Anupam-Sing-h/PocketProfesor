BEGIN;

CREATE INDEX contents_library_page ON public.contents (owner_id, created_at DESC, id DESC);

CREATE FUNCTION public.library_content_page(
    p_limit integer, p_search text, p_source_type text,
    p_before_created_at timestamptz, p_before_id uuid
)
RETURNS TABLE (
    id uuid, title text, source_type text, status text, thumbnail_url text,
    page_count integer, duration text, created_at timestamptz
)
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = ''
AS $$
    SELECT c.id, c.title, c.source_type, c.status, c.thumbnail_url, c.page_count, c.duration, c.created_at
    FROM public.contents AS c
    WHERE c.owner_id = (SELECT auth.uid())
      AND (p_source_type IS NULL OR c.source_type = p_source_type)
      AND (p_search IS NULL OR strpos(lower(c.title), lower(p_search)) > 0)
      AND ((p_before_created_at IS NULL AND p_before_id IS NULL)
           OR (c.created_at, c.id) < (p_before_created_at, p_before_id))
    ORDER BY c.created_at DESC, c.id DESC
    LIMIT least(greatest(coalesce(p_limit, 24), 0), 51);
$$;

REVOKE ALL ON FUNCTION public.library_content_page(integer, text, text, timestamptz, uuid)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.library_content_page(integer, text, text, timestamptz, uuid) TO authenticated;

COMMIT;
