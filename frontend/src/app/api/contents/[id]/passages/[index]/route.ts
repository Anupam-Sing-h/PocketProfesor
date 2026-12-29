import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request, { params }: { params: Promise<{ id: string; index: string }> }) {
    const { id, index } = await params;
    return proxyJson(request, `/contents/${encodeURIComponent(id)}/passages/${encodeURIComponent(index)}`, "Failed to fetch source passage");
}
