import { proxyJsonPost } from "@/lib/api-proxy";

export async function POST(request: Request) {
    return proxyJsonPost(request, "/generate-study-material", "Could not generate study material. You can still open your saved version.");
}
