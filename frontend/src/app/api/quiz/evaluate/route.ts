import { proxyJsonPost } from "@/lib/api-proxy";

export async function POST(request: Request) {
    return proxyJsonPost(request, "/quiz/evaluate", "Failed to evaluate quiz");
}
