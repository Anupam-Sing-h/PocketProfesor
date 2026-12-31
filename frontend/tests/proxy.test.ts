import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { POST as chat } from "@/app/api/chat/route";
import { GET as getHistory, DELETE as deleteHistory } from "@/app/api/chat/history/[id]/route";
import { GET as getContents } from "@/app/api/contents/route";
import { GET as getContentSummaries } from "@/app/api/content-summaries/route";
import { GET as getLibraryPage } from "@/app/api/content-summaries/page/route";
import { GET as getContent, DELETE as deleteContent } from "@/app/api/contents/[id]/route";
import { GET as getContentPreview } from "@/app/api/contents/[id]/preview/route";
import { GET as getContentSummary } from "@/app/api/contents/[id]/summary/route";
import { GET as getStudyOverview } from "@/app/api/study-overview/[id]/route";
import { GET as getFlashcards } from "@/app/api/flashcards/[id]/route";
import { GET as getReviewQueue } from "@/app/api/review-queue/route";
import { GET as getReviewHistory } from "@/app/api/review-history/route";
import { POST as rateFlashcard } from "@/app/api/flashcard-review-events/route";
import { POST as addQuizReviewCard } from "@/app/api/quiz/review-card/route";
import { POST as generateFlashcards } from "@/app/api/generate-flashcards/route";
import { POST as generateQuiz } from "@/app/api/generate-quiz/route";
import { POST as processPdf } from "@/app/api/process-pdf/route";
import { POST as processVideo } from "@/app/api/process-video/route";
import { GET as getQuiz } from "@/app/api/quiz/[id]/route";
import { POST as evaluateQuiz } from "@/app/api/quiz/evaluate/route";
import { GET as getProgress } from "@/app/api/study-progress/[id]/route";
import { POST as reviewCard } from "@/app/api/study-progress/[id]/flashcard-reviewed/route";

const videoUrl = "https://www.youtube.com/watch?v=abcdefghijk";
const authorization = "Bearer fixture-token";
const importKey = crypto.randomUUID();
const account = { id: "fixture-account", role: "authenticated", is_anonymous: false };

function signedIn(upstream: (url: URL | string, options: RequestInit) => Promise<Response>) {
    vi.stubGlobal("fetch", (url: URL | string, options: RequestInit) =>
        String(url) === "http://localhost:54321/auth/v1/user"
            ? Promise.resolve(Response.json(account))
            : upstream(url, options));
}

function postJson(body: unknown): NextRequest {
    return new NextRequest("http://localhost/api", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: authorization, "Idempotency-Key": importKey },
        body: JSON.stringify(body),
    });
}

describe("Next.js API proxy", () => {
    beforeEach(() => {
        vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://localhost:54321");
        vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "fixture-anon");
        vi.stubEnv("BACKEND_URL", "http://localhost:8000");
    });

    const requests = [
        ["GET", "/contents", getContents],
        ["GET", "/content-summaries?limit=3", getContentSummaries],
        ["GET", "/content-summaries/page?limit=24&q=100%25_*&source_type=pdf&before_created_at=2026-12-29T12%3A00%3A00Z&before_id=doc", getLibraryPage],
        ["GET", "/contents/doc", getContent],
        ["GET", "/contents/doc/preview", getContentPreview],
        ["GET", "/contents/doc/summary", getContentSummary],
        ["GET", "/study-overview/doc", getStudyOverview],
        ["DELETE", "/contents/doc", deleteContent],
        ["GET", "/chat/history/doc", getHistory],
        ["DELETE", "/chat/history/doc", deleteHistory],
        ["GET", "/flashcards/doc", getFlashcards],
        ["GET", "/review-queue?content_id=doc", getReviewQueue],
        ["GET", "/review-history", getReviewHistory],
        ["POST", "/flashcard-review-events", rateFlashcard],
        ["POST", "/quiz/review-card", addQuizReviewCard],
        ["POST", "/generate-flashcards", generateFlashcards],
        ["POST", "/generate-quiz", generateQuiz],
        ["GET", "/quiz/doc", getQuiz],
        ["POST", "/quiz/evaluate", evaluateQuiz],
        ["GET", "/study-progress/doc", getProgress],
        ["POST", "/study-progress/doc/flashcard-reviewed", reviewCard],
    ] as const;

    it.each(requests)("protects and forwards %s %s", async (method, path, route) => {
        const upstream = vi.fn().mockResolvedValue(Response.json({}));
        signedIn(upstream);
        const url = `http://localhost/api${path}`;
        const context = { params: Promise.resolve({ id: "doc" }) };

        const anonymous = await route(new Request(url, { method }), context);
        expect(anonymous.status).toBe(401);
        expect(upstream).not.toHaveBeenCalled();

        const request = new Request(url, { method, headers: { Authorization: authorization }, body: method === "POST" ? "{}" : undefined });
        const response = await route(request, context);
        expect(response.status).toBe(200);
        expect(response.headers.get("Cache-Control")).toBe("private, no-store");
        expect(upstream).toHaveBeenCalledExactlyOnceWith(`http://localhost:8000${path}`, expect.objectContaining({
            method, cache: "no-store", headers: expect.any(Headers),
        }));
        expect(upstream.mock.calls[0][1].headers.get("Authorization")).toBe(authorization);
    });

    it.each([generateQuiz, chat, processVideo])("rejects an invalid session before malformed JSON", async route => {
        const upstream = vi.fn().mockResolvedValue(new Response(null, { status: 401 }));
        vi.stubGlobal("fetch", upstream);
        const request = new Request("http://localhost/api", {
            method: "POST", headers: { Authorization: authorization }, body: "{",
        });
        expect((await route(request)).status).toBe(401);
        expect(request.bodyUsed).toBe(false);
        expect(upstream).toHaveBeenCalledExactlyOnceWith(
            new URL("http://localhost:54321/auth/v1/user"), expect.anything(),
        );
    });

    it("rejects an oversized video request before forwarding it", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json({ status: "processing" }));
        signedIn(upstream);

        const response = await processVideo(postJson({ url: videoUrl, extra: "a".repeat(64 * 1024) }));

        expect(response.status).toBe(413);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("rejects a PDF larger than 20 MiB before forwarding it", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json(account));
        vi.stubGlobal("fetch", upstream);
        const formData = new FormData();
        formData.set("file", new File([new Uint8Array(20 * 1024 * 1024 + 1)], "fixture.pdf", {
            type: "application/pdf",
        }));

        const request = new NextRequest("http://localhost/api/process-pdf", {
            method: "POST",
            headers: { Authorization: authorization },
            body: formData,
        });
        const response = await processPdf(request);

        expect(response.status).toBe(413);
        expect(upstream).toHaveBeenCalledExactlyOnceWith(
            new URL("http://localhost:54321/auth/v1/user"),
            expect.objectContaining({ headers: expect.objectContaining({ Authorization: authorization }) }),
        );
    });

    it("verifies PDFs before reading their bodies and forwards signed-in uploads", async () => {
        const body = new FormData();
        body.set("file", new File(["fixture"], "fixture.pdf", { type: "application/pdf" }));
        const request = () => new NextRequest("http://localhost/api/process-pdf", {
            method: "POST", body, headers: { Authorization: authorization, "Idempotency-Key": importKey },
        });
        const upstream = vi.fn()
            .mockResolvedValueOnce(new Response(null, { status: 401 }))
            .mockResolvedValueOnce(Response.json(account))
            .mockResolvedValueOnce(Response.json({ status: "processing" }));
        vi.stubGlobal("fetch", upstream);
        const rejected = request();
        expect((await processPdf(rejected)).status).toBe(401);
        expect(rejected.bodyUsed).toBe(false);
        expect(upstream).toHaveBeenCalledTimes(1);
        expect((await processPdf(request())).status).toBe(200);
        const [url, options] = upstream.mock.calls[2];
        expect(url).toBe("http://localhost:8000/process-pdf");
        expect(options.headers.get("Authorization")).toBe(authorization);
        expect(options.headers.get("Idempotency-Key")).toBe(importKey);
    });

    it("rejects an oversized chat message before forwarding it", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json({}));
        signedIn(upstream);

        const response = await chat(postJson({ message: "🌍".repeat(4001) }));

        expect(response.status).toBe(413);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("forwards a chat message at the character limit and preserves the stream", async () => {
        const message = "🌍".repeat(4000);
        const upstream = vi.fn().mockResolvedValue(new Response("data: [DONE]\n\n", {
            headers: { "X-Usage-Warning": "90", "X-Usage-Reset": "2026-12-19T00:00:00+00:00" },
        }));
        signedIn(upstream);

        const response = await chat(postJson({ message }));

        expect(response.status).toBe(200);
        expect(response.headers.get("content-type")).toBe("text/event-stream");
        expect(response.headers.get("cache-control")).toBe("private, no-store");
        expect(response.headers.get("x-usage-warning")).toBe("90");
        expect(response.headers.get("x-usage-reset")).toBe("2026-12-19T00:00:00+00:00");
        expect(await response.text()).toBe("data: [DONE]\n\n");
        expect(upstream).toHaveBeenCalledExactlyOnceWith(
            expect.stringMatching(/\/chat$/),
            expect.objectContaining({ body: JSON.stringify({ message }) }),
        );
        expect(upstream.mock.calls[0][1].headers.get("Authorization")).toBe(authorization);
    });

    it("forwards a video import directly to the backend and preserves its rate limit", async () => {
        const upstream = vi.fn().mockResolvedValue(new Response(null, {
            status: 429, headers: { "Retry-After": "30" },
        }));
        signedIn(upstream);

        const response = await processVideo(postJson({ url: videoUrl }));

        expect(response.status).toBe(429);
        expect(response.headers.get("Retry-After")).toBe("30");
        expect(upstream).toHaveBeenCalledExactlyOnceWith("http://localhost:8000/process-video", expect.objectContaining({
            body: JSON.stringify({ url: videoUrl }),
        }));
        const headers = upstream.mock.calls[0][1].headers;
        expect(headers.get("Authorization")).toBe(authorization);
        expect(headers.get("Idempotency-Key")).toBe(importKey);
    });

    it("blocks video processing in the read-only seeded demo", async () => {
        const upstream = vi.fn();
        vi.stubGlobal("fetch", upstream);
        vi.stubEnv("SEEDED_DEMO", "1");

        const response = await processVideo(postJson({ url: videoUrl }));

        expect(response.status).toBe(405);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("preserves the retry delay when the backend is at capacity", async () => {
        const upstream = vi.fn().mockResolvedValue(new Response(null, {
            status: 503,
            headers: { "Retry-After": "1" },
        }));
        signedIn(upstream);

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(503);
        expect(response.headers.get("retry-after")).toBe("1");
        expect(await response.json()).toMatchObject({ error_code: "capacity_exhausted" });
    });

    it("returns a safe message when the upstream returns internal text", async () => {
        const upstream = vi.fn().mockResolvedValue(
            Response.json({ detail: "fixture-internal-error" }, { status: 500 }),
        );
        signedIn(upstream);

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(500);
        expect(await response.json()).toEqual({ detail: "Failed to generate flashcards" });
    });

    it("does not expose fetch exceptions in JSON", async () => {
        using log = vi.spyOn(console, "error").mockImplementation(() => undefined);
        signedIn(vi.fn().mockRejectedValue(new Error("fixture-internal-error")));

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(500);
        expect(await response.json()).toEqual({ detail: "Failed to generate flashcards" });
        expect(log).toHaveBeenCalledExactlyOnceWith("Failed to generate flashcards");
    });
});
