import { proxyJson } from "@/lib/api-proxy";

export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
    const { id } = await params;
    return proxyJson(
        request,
        `/study-progress/${encodeURIComponent(id)}/flashcard-reviewed`,
        "Failed to update flashcard progress",
    );
}
