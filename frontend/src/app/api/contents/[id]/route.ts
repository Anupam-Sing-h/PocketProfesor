import { proxyJson } from "@/lib/api-proxy";

type Context = { params: Promise<{ id: string }> };

export async function GET(_request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(`/contents/${encodeURIComponent(id)}`, "Failed to fetch content", { cache: "no-store" });
}

export async function DELETE(_request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(`/contents/${encodeURIComponent(id)}`, "Failed to delete content", { method: "DELETE" });
}
