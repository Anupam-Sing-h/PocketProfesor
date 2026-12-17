import { proxyJson } from "@/lib/api-proxy";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(request, `/chat/history/${encodeURIComponent(id)}`, "Failed to fetch chat history");
}

export async function DELETE(request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(request, `/chat/history/${encodeURIComponent(id)}`, "Failed to clear chat history");
}
