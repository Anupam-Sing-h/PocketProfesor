import { proxyJsonPost } from "@/lib/api-proxy";

export async function POST(request: Request) {
    return proxyJsonPost(request, "/generate-flashcards", "Failed to generate flashcards");
}
