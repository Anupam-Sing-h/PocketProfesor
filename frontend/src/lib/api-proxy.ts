import { NextResponse } from "next/server";

import { pdfMiB } from "./profile";
import { stagingSecret } from "./staging-server";

export { pdfBytes as PDF_MAX_BYTES } from "./profile";

function proxyCredential() {
    try {
        return stagingSecret();
    } catch {
        throw new RequestError("The service is unavailable.", 503);
    }
}

const JSON_MAX_BYTES = 64 * 1024;

export class RequestError extends Error {
    constructor(message: string, readonly status: number, readonly code?: string) {
        super(message);
    }
}

export function errorResponse(detail: string, status: number, errorCode?: string, headers?: HeadersInit) {
    const responseHeaders = new Headers(headers);
    responseHeaders.set("Cache-Control", "private, no-store");
    if (status === 401) responseHeaders.set("WWW-Authenticate", "Bearer");
    return NextResponse.json(
        errorCode ? { detail, error_code: errorCode } : { detail },
        { status, headers: responseHeaders },
    );
}

export function proxyError(error: unknown, fallback: string) {
    if (error instanceof RequestError) {
        return errorResponse(error.message, error.status, error.code);
    }
    console.error(fallback);
    return errorResponse(fallback, 500);
}

export async function readBody(request: Request, limit: number): Promise<ArrayBuffer> {
    const tooLarge = new RequestError("Request body is too large", 413, "request_too_large");
    const contentLength = request.headers.get("content-length");
    if (contentLength !== null && Number(contentLength) > limit) throw tooLarge;
    if (!request.body) return new ArrayBuffer(0);

    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    try {
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            size += value.byteLength;
            if (size > limit) {
                void reader.cancel().catch(() => undefined);
                throw tooLarge;
            }
            chunks.push(value);
        }
    } finally {
        reader.releaseLock();
    }

    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
        bytes.set(chunk, offset);
        offset += chunk.byteLength;
    }
    return bytes.buffer;
}

export async function readJson(request: Request): Promise<Record<string, unknown>> {
    await verifySession(request);
    const text = new TextDecoder().decode(await readBody(request, JSON_MAX_BYTES));
    try {
        const body: unknown = JSON.parse(text);
        if (body && typeof body === "object" && !Array.isArray(body)) {
            return body as Record<string, unknown>;
        }
    } catch {
        // Both invalid JSON and non-object inputs use the same response.
    }
    throw new RequestError("Expected a JSON object", 400);
}

export function exceedsCharacters(value: string, max: number): boolean {
    if (value.length <= max) return false;
    let consumed = 0;
    for (const character of value) {
        consumed += character.length;
        if (--max === 0) return consumed < value.length;
    }
    return false;
}

export function requireBearer(request: Request) {
    const authorization = request.headers.get("Authorization");
    if (!authorization || !/^Bearer [^\s,]+$/i.test(authorization)) {
        throw new RequestError("Please sign in to continue.", 401);
    }
    return authorization;
}

export async function verifySession(request: Request) {
    const authorization = requireBearer(request);
    proxyCredential();
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    const unavailable = new RequestError("Sign-in verification is unavailable. Please try again shortly.", 503);
    if (!url || !key) throw unavailable;
    const response = await fetch(new URL("/auth/v1/user", url), {
        headers: { apikey: key, Authorization: authorization },
        cache: "no-store",
        redirect: "error",
        signal: request.signal,
    }).catch(() => { throw unavailable; });
    if ([400, 401, 403, 422].includes(response.status)) {
        throw new RequestError("Please sign in to continue.", 401);
    }
    if (!response.ok) throw unavailable;
    const user = await response.json().catch(() => null);
    if (!user?.id || user.role !== "authenticated" || user.is_anonymous) {
        throw new RequestError("Please sign in to continue.", 401);
    }
}

export function backendFetch(request: Request, path: string, options?: RequestInit) {
    const base = process.env.BACKEND_URL || "http://localhost:8000";
    const headers = new Headers(options?.headers);
    headers.set("Authorization", requireBearer(request));
    const secret = proxyCredential();
    headers.delete("X-Study-Proxy");
    if (secret) headers.set("X-Study-Proxy", secret);
    const idempotencyKey = request.headers.get("Idempotency-Key");
    if (idempotencyKey) headers.set("Idempotency-Key", idempotencyKey);
    return fetch(`${base}${path}`, {
        ...options,
        headers,
        cache: "no-store",
        redirect: "error",
        signal: request.signal,
    });
}

export function postJson(request: Request, path: string, body: Record<string, unknown>) {
    return backendFetch(request, path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
}

export function capacityResponse() {
    return errorResponse(
        "The service is busy. Please try again shortly.",
        503,
        "capacity_exhausted",
        { "Retry-After": "1" },
    );
}

export function usageHeaders(response: Response) {
    const headers = new Headers({ "Cache-Control": "private, no-store" });
    for (const name of ["X-Usage-Warning", "X-Usage-Reset"]) {
        const value = response.headers.get(name);
        if (value) headers.set(name, value);
    }
    return headers;
}

export async function upstreamError(response: Response, fallback: string) {
    if (response.status === 422) {
        const body = await response.json().catch(() => null);
        if (body?.error_code === "insufficient_source") {
            return errorResponse("There is not enough source material to generate this.", 422, "insufficient_source");
        }
        return errorResponse("Check the request fields and try again.", 422);
    }
    if (response.status === 413) {
        const body = await response.json().catch(() => null);
        switch (body?.error_code) {
            case "pdf_too_large":
                return errorResponse(`PDF files must be at most ${pdfMiB} MiB and 200 pages.`, 413, "pdf_too_large");
            case "transcript_too_large":
                return errorResponse("Transcripts must be 200,000 characters or fewer.", 413, "transcript_too_large");
            case "chat_too_long":
                return errorResponse("Chat messages must be 4,000 characters or fewer.", 413, "chat_too_long");
            default:
                return errorResponse("The request exceeds the allowed size.", 413, "request_too_large");
        }
    }
    void response.body?.cancel().catch(() => undefined);
    if (response.status === 503 && response.headers.get("Retry-After") === "1") {
        return capacityResponse();
    }
    const detail = {
        401: "Please sign in to continue.",
        429: "Too many requests. Please try again shortly.",
        503: "The service is unavailable. Please try again shortly.",
    }[response.status] ?? fallback;
    if (response.status === 429) {
        const headers = usageHeaders(response);
        const retryAfter = response.headers.get("Retry-After");
        if (retryAfter) headers.set("Retry-After", retryAfter);
        return errorResponse(detail, response.status, undefined, headers);
    }
    return errorResponse(detail, response.status);
}

export async function jsonResponse(response: Response, fallback: string) {
    if (!response.ok) return upstreamError(response, fallback);
    return NextResponse.json(await response.json(), {
        status: response.status,
        headers: usageHeaders(response),
    });
}

export async function proxyJson(request: Request, path: string, fallback: string) {
    try {
        return await jsonResponse(await backendFetch(request, path, { method: request.method }), fallback);
    } catch (error) {
        return proxyError(error, fallback);
    }
}

export async function proxyJsonPost(request: Request, path: string, fallback: string) {
    try {
        return await jsonResponse(await postJson(request, path, await readJson(request)), fallback);
    } catch (error) {
        return proxyError(error, fallback);
    }
}
