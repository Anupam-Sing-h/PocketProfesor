import { proxyJson } from "@/lib/api-proxy";

export async function POST(_request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(
        `/study-progress/${encodeURIComponent(id)}/flashcard-reviewed`,
        "Failed to update flashcard progress",
        { method: "POST" },
    );
}
