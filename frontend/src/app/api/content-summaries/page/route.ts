import { proxyJson } from "@/lib/api-proxy";

export async function GET(request: Request) {
    const source = new URL(request.url).searchParams;
    const query = new URLSearchParams();
    for (const name of ["limit", "q", "source_type", "before_created_at", "before_id"]) {
        const value = source.get(name);
        if (value !== null) query.set(name, value);
    }
    const path = query.size ? `/content-summaries/page?${query}` : "/content-summaries/page";
    return proxyJson(request, path, "Failed to fetch library page");
}
