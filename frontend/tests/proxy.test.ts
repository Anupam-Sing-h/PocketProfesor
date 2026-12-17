import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { POST as chat } from "@/app/api/chat/route";
import { POST as generateFlashcards } from "@/app/api/generate-flashcards/route";
import { POST as processPdf } from "@/app/api/process-pdf/route";
import { POST as processVideo } from "@/app/api/process-video/route";

const { fetchTranscript } = vi.hoisted(() => ({ fetchTranscript: vi.fn() }));
vi.mock("@/lib/youtube-transcript", () => ({ fetchTranscript }));

const videoUrl = "https://www.youtube.com/watch?v=abcdefghijk";

function postJson(body: unknown): NextRequest {
    return new NextRequest("http://localhost/api", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
}

describe("Next.js API proxy", () => {
    beforeEach(() => {
        fetchTranscript.mockReset();
    });

    it("rejects an oversized video request before fetching a transcript", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json({ status: "processing" }));
        vi.stubGlobal("fetch", upstream);
        fetchTranscript.mockResolvedValue({ transcriptText: "Fixture transcript" });

        const response = await processVideo(postJson({ url: videoUrl, extra: "a".repeat(64 * 1024) }));

        expect(response.status).toBe(413);
        expect(fetchTranscript).not.toHaveBeenCalled();
        expect(upstream).not.toHaveBeenCalled();
    });

    it("rejects a PDF larger than 20 MiB before forwarding it", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json({ status: "processing" }));
        vi.stubGlobal("fetch", upstream);
        const formData = new FormData();
        formData.set("file", new File([new Uint8Array(20 * 1024 * 1024 + 1)], "fixture.pdf", {
            type: "application/pdf",
        }));

        const request = new NextRequest("http://localhost/api/process-pdf", {
            method: "POST",
            body: formData,
        });
        const response = await processPdf(request);

        expect(response.status).toBe(413);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("rejects an oversized chat message before forwarding it", async () => {
        const upstream = vi.fn().mockResolvedValue(Response.json({}));
        vi.stubGlobal("fetch", upstream);

        const response = await chat(postJson({ message: "🌍".repeat(4001) }));

        expect(response.status).toBe(413);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("forwards a chat message at the character limit and preserves the stream", async () => {
        const message = "🌍".repeat(4000);
        const upstream = vi.fn().mockResolvedValue(new Response("data: [DONE]\n\n"));
        vi.stubGlobal("fetch", upstream);

        const response = await chat(postJson({ message }));

        expect(response.status).toBe(200);
        expect(response.headers.get("content-type")).toBe("text/event-stream");
        expect(await response.text()).toBe("data: [DONE]\n\n");
        expect(upstream).toHaveBeenCalledExactlyOnceWith(
            expect.stringMatching(/\/chat$/),
            expect.objectContaining({ body: JSON.stringify({ message }) }),
        );
    });

    it("rejects an oversized fetched transcript before backend processing", async () => {
        const upstream = vi.fn();
        vi.stubGlobal("fetch", upstream);
        fetchTranscript.mockResolvedValue({ transcriptText: "a".repeat(200001) });

        const response = await processVideo(postJson({ url: videoUrl }));

        expect(response.status).toBe(413);
        expect(upstream).not.toHaveBeenCalled();
    });

    it("blocks video processing in the read-only seeded demo", async () => {
        const upstream = vi.fn();
        vi.stubGlobal("fetch", upstream);
        vi.stubEnv("SEEDED_DEMO", "1");

        const response = await processVideo(postJson({ url: videoUrl }));

        expect(response.status).toBe(405);
        expect(fetchTranscript).not.toHaveBeenCalled();
        expect(upstream).not.toHaveBeenCalled();
    });

    it("preserves the retry delay when the backend is at capacity", async () => {
        const upstream = vi.fn().mockResolvedValue(new Response(null, {
            status: 503,
            headers: { "Retry-After": "1" },
        }));
        vi.stubGlobal("fetch", upstream);

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(503);
        expect(response.headers.get("retry-after")).toBe("1");
        expect(await response.json()).toMatchObject({ error_code: "capacity_exhausted" });
    });

    it("returns a safe message when the upstream returns internal text", async () => {
        const upstream = vi.fn().mockResolvedValue(
            Response.json({ detail: "fixture-internal-error" }, { status: 500 }),
        );
        vi.stubGlobal("fetch", upstream);

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(500);
        expect(await response.json()).toEqual({ detail: "Failed to generate flashcards" });
    });

    it("does not expose fetch exceptions in JSON", async () => {
        using log = vi.spyOn(console, "error").mockImplementation(() => undefined);
        vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("fixture-internal-error")));

        const response = await generateFlashcards(postJson({ content_id: "material-1" }));

        expect(response.status).toBe(500);
        expect(await response.json()).toEqual({ detail: "Failed to generate flashcards" });
        expect(log).toHaveBeenCalledExactlyOnceWith("Failed to generate flashcards");
    });
});
