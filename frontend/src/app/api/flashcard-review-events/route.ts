import { proxyJsonPost } from "@/lib/api-proxy";

export function POST(request: Request) {
    return proxyJsonPost(request, "/flashcard-review-events", "Failed to save review");
}
