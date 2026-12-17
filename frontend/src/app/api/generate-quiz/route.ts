import { proxyJsonPost } from "@/lib/api-proxy";

export async function POST(request: Request) {
    return proxyJsonPost(request, "/generate-quiz", "Failed to generate quiz");
}
