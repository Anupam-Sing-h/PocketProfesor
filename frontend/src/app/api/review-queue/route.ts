import { proxyJson } from "@/lib/api-proxy";

export function GET(request: Request) {
    const contentId = new URL(request.url).searchParams.get("content_id");
    const query = contentId === null ? "" : `?content_id=${encodeURIComponent(contentId)}`;
    return proxyJson(request, `/review-queue${query}`, "Failed to load reviews");
}
