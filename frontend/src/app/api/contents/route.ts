import { proxyJson } from "@/lib/api-proxy";

export async function GET() {
    return proxyJson("/contents", "Failed to fetch contents", { cache: "no-store" });
}
