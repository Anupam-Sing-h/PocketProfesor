import { synthetic } from "@/lib/profile";
import { errorResponse, proxyError, proxyJsonPost, requireBearer } from "@/lib/api-proxy";

export async function POST(request: Request) {
    const fallback = "Failed to process video";
    try {
        requireBearer(request);
        if (synthetic) return errorResponse("External videos are disabled in staging.", 403);
        if (process.env.SEEDED_DEMO === "1") {
            return errorResponse("The seeded demo is read-only.", 405);
        }
        return proxyJsonPost(request, "/process-video", fallback);
    } catch (error) {
        return proxyError(error, fallback);
    }
}
