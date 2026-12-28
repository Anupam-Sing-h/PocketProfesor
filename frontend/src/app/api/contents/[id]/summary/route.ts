import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(request, `/contents/${encodeURIComponent(id)}/summary`, "Failed to fetch document details");
}
