import { proxyJson } from "@/lib/api-proxy";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(`/flashcards/${encodeURIComponent(id)}`, "Failed to fetch flashcards", { cache: "no-store" });
}
