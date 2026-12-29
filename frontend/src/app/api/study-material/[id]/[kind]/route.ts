import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request, { params }: { params: Promise<{ id: string; kind: string }> }) {
    const { id, kind } = await params;
    return proxyJson(request, `/study-material/${encodeURIComponent(id)}/${encodeURIComponent(kind)}`, "Could not load study material.");
}
