import { NextResponse } from "next/server";
import { exceedsCharacters, postJson, proxyError, readJson, RequestError, requireBearer, upstreamError, usageHeaders } from "@/lib/api-proxy";

export async function POST(request: Request) {
    const fallback = "Failed to connect to chat";
    try {
        requireBearer(request);
        const body = await readJson(request);
        if (typeof body.message === "string" && exceedsCharacters(body.message, 4000)) {
            throw new RequestError("Chat messages must be 4,000 characters or fewer.", 413, "chat_too_long");
        }
        const response = await postJson(request, "/chat", body);
        if (!response.ok) return await upstreamError(response, fallback);

        const headers = usageHeaders(response);
        headers.set("Content-Type", "text/event-stream");
        return new NextResponse(response.body, { headers });
    } catch (error) {
        return proxyError(error, fallback);
    }
}
