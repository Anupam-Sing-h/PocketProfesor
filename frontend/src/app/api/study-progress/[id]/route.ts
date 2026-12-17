import { proxyJson } from "@/lib/api-proxy";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(`/study-progress/${encodeURIComponent(id)}`, "Failed to fetch study progress", { cache: "no-store" });
}
