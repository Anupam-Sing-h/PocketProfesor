import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request, { params }: { params: Promise<{ id: string; index: string }> }) {
    const { id, index } = await params;
    const sourceId = new URL(request.url).searchParams.get("source_id");
    const query = sourceId ? `?${new URLSearchParams({ source_id: sourceId })}` : "";
    return proxyJson(request, `/contents/${encodeURIComponent(id)}/passages/${encodeURIComponent(index)}${query}`, "Failed to fetch source passage");
}
