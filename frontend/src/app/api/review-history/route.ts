import { proxyJson } from "@/lib/api-proxy";

export function GET(request: Request) {
    return proxyJson(request, "/review-history", "Failed to download review history");
}
