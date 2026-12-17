import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(request, `/study-progress/${encodeURIComponent(id)}`, "Failed to fetch study progress");
}
