import { proxyJson } from "@/lib/api-proxy";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(request, `/contents/${encodeURIComponent(id)}`, "Failed to fetch content");
}

export async function DELETE(request: Request, { params }: Context) {
    const { id } = await params;
    return proxyJson(request, `/contents/${encodeURIComponent(id)}`, "Failed to delete content");
}
