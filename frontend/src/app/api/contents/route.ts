import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request) {
    return proxyJson(request, "/contents", "Failed to fetch contents");
}
