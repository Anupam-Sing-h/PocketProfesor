import { proxyJson } from "@/lib/api-proxy";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(`/chat/history/${encodeURIComponent(id)}`, "Failed to fetch chat history", { cache: "no-store" });
}

export async function DELETE(_request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(`/chat/history/${encodeURIComponent(id)}`, "Failed to clear chat history", { method: "DELETE" });
}
