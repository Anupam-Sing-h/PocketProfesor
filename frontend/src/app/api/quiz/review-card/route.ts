import { proxyJsonPost } from "@/lib/api-proxy";

export function POST(request: Request) {
    return proxyJsonPost(request, "/quiz/review-card", "Failed to add review card");
}
