import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request) {
    const limit = new URL(request.url).searchParams.get("limit");
    const query = limit === null ? "" : `?${new URLSearchParams({ limit })}`;
    return proxyJson(request, `/content-summaries${query}`, "Failed to fetch content summaries");
}
