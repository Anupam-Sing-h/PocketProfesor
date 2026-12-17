import { NextResponse } from "next/server";
import { exceedsCharacters, postJson, proxyError, readJson, RequestError, upstreamError } from "@/lib/api-proxy";

export async function POST(request: Request) {
    const fallback = "Failed to connect to chat";
    try {
        const body = await readJson(request);
        if (typeof body.message === "string" && exceedsCharacters(body.message, 4000)) {
            throw new RequestError("Chat messages must be 4,000 characters or fewer.", 413, "chat_too_long");
        }
        const response = await postJson("/chat", body);
        if (!response.ok) return await upstreamError(response, fallback);

        return new NextResponse(response.body, {
            headers: {
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        });
    } catch (error) {
        return proxyError(error, fallback);
    }
}
