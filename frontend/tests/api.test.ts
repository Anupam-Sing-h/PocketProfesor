import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { getSessionNotice } from "@/lib/session";
import { toast } from "sonner";
import { fixtureToken, installFixtureSession } from "./session-fixture";

const lesson = "11111111-1111-1111-1111-111111111111";
const copy = "22222222-2222-2222-2222-222222222222";

function samplePdf(text = "synthetic content", name = "synthetic.pdf") {
    return new File([text], name, { type: "application/pdf" });
}

function pdfAccepted(contentId = lesson) {
    return Response.json({ content_id: contentId, title: "Synthetic", status: "processing" });
}

beforeEach(() => {
    installFixtureSession();
});

afterEach(() => {
    vi.useRealTimers();
});

describe("API session", () => {
    it("sends the bearer with no-store and rejects a response after the account changes", async () => {
        const { storage, token } = installFixtureSession();
        const delayed = Promise.withResolvers<Response>();
        const fetchMock = vi.fn(() => delayed.promise);
        vi.stubGlobal("fetch", fetchMock);
        const pending = api.getContents();

        expect(fetchMock).toHaveBeenCalledExactlyOnceWith(expect.any(String), expect.objectContaining({
            cache: "no-store",
            headers: new Headers({ Authorization: `Bearer ${token}` }),
        }));
        storage.set("pocketprofessor.accessToken", fixtureToken(undefined, "different-user"));
        delayed.resolve(Response.json({ contents: ["private"] }));
        await expect(pending).rejects.toMatchObject({ status: 401 });
    });

    it("clears a rejected session and prevents further protected requests", async () => {
        installFixtureSession();
        const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 401 }));
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.getContents()).rejects.toMatchObject({ status: 401 });
        await expect(api.getContents()).rejects.toMatchObject({ status: 401 });
        expect(getSessionNotice()).toBe("ended");
        expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    it("does not replace the current session with a notice from a stale rejection", async () => {
        const { storage } = installFixtureSession();
        const delayed = Promise.withResolvers<Response>();
        vi.stubGlobal("fetch", vi.fn(() => delayed.promise));
        const pending = api.getContents();

        storage.set("pocketprofessor.accessToken", fixtureToken(undefined, "different-user"));
        delayed.resolve(new Response(null, { status: 401 }));
        await expect(pending).rejects.toMatchObject({ status: 401 });
        expect(getSessionNotice()).toBeNull();
    });

    it("shows rate limits and sends a different UUID on each import", async () => {
        const fetchMock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>()
            .mockImplementation(async () => new Response(null, { status: 429, headers: { "Retry-After": "15" } }));
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.processVideo("https://youtu.be/abcdefghijk")).rejects.toMatchObject({
            status: 429, message: "Study requests are limited right now. Try again in 15 seconds.",
        });
        await expect(api.processPdf(new File([], "test.pdf"))).rejects.toMatchObject({ status: 429 });
        const keys = fetchMock.mock.calls.map(([, { headers }]) => new Headers(headers).get("Idempotency-Key"));
        expect(keys).toHaveLength(2);
        expect(new Set(keys).size).toBe(2);
        for (const key of keys) expect(key).toMatch(/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/);
    });

    it("shows a daily usage warning when a request succeeds", async () => {
        using warning = vi.spyOn(toast, "warning").mockImplementation(() => "");
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, {
            headers: { "X-Usage-Warning": "75", "X-Usage-Reset": "2026-12-19T00:00:00+00:00" },
        })));

        await expect(api.generateQuiz("fixture")).resolves.toEqual({});
        expect(warning).toHaveBeenCalledExactlyOnceWith(
            "Daily study usage has reached 75% of a limit.", expect.any(Object),
        );
    });
});

describe("PDF upload recovery", () => {
    it("stores the ID before a lost response and reuses it on reselection after a refresh", async () => {
        const { storage } = installFixtureSession();
        const observed: Array<string | null> = [];
        vi.stubGlobal("fetch", vi.fn(async (_url: string, options: RequestInit) => {
            const key = new Headers(options.headers).get("Idempotency-Key");
            const saved = [...storage.values()].find(value => value.includes(key ?? "invalid request ID"));
            expect(saved).toBeDefined();
            expect(saved).not.toContain("synthetic content");
            expect(saved).not.toContain("synthetic.pdf");
            observed.push(key);
            if (observed.length === 1) throw new TypeError("Connection lost");
            return pdfAccepted();
        }));

        await expect(api.processPdf(samplePdf())).rejects.toThrow("Connection lost");
        vi.resetModules();
        const { api: refreshed } = await import("@/lib/api");
        await expect(refreshed.processPdf(samplePdf())).resolves.toMatchObject({ content_id: lesson });
        expect(refreshed.canResumePdf(lesson)).toBe(true);
        expect(observed).toHaveLength(2);
        expect(observed[0]).toBeTruthy();
        expect(observed[1]).toBe(observed[0]);
    });

    it("resumes a linked lesson only for its account and original file after refresh", async () => {
        const { storage, token } = installFixtureSession();
        const fetchMock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>()
            .mockImplementation(async () => pdfAccepted());
        vi.stubGlobal("fetch", fetchMock);
        await api.processPdf(samplePdf());
        vi.resetModules();
        const { api: refreshed } = await import("@/lib/api");
        expect(refreshed.canResumePdf(lesson)).toBe(true);
        await expect(refreshed.resumePdf(lesson, samplePdf("wrong file"))).rejects.toThrow("original PDF");
        await expect(refreshed.resumePdf(lesson, samplePdf(undefined, "renamed.pdf"))).rejects.toThrow("original PDF");
        storage.set("pocketprofessor.accessToken", fixtureToken(undefined, "different-user"));
        expect(refreshed.canResumePdf(lesson)).toBe(false);
        await expect(refreshed.resumePdf(lesson, samplePdf())).rejects.toThrow("original PDF");
        expect(fetchMock).toHaveBeenCalledTimes(1);

        storage.set("pocketprofessor.accessToken", token!);
        await expect(refreshed.resumePdf(lesson, samplePdf())).resolves.toMatchObject({ content_id: lesson });
        const [first, retry] = fetchMock.mock.calls.map(([, { headers }]) => new Headers(headers).get("Idempotency-Key"));
        expect(first).toBeTruthy();
        expect(retry).toBe(first);
    });

    it("rejects a different lesson returned by the resume request", async () => {
        const fetchMock = vi.fn().mockResolvedValueOnce(pdfAccepted()).mockResolvedValueOnce(pdfAccepted(copy));
        vi.stubGlobal("fetch", fetchMock);
        await api.processPdf(samplePdf());
        await expect(api.resumePdf(lesson, samplePdf())).rejects.toThrow("different PDF lesson");
        expect(api.canResumePdf(lesson)).toBe(true);
        expect(api.canResumePdf(copy)).toBe(false);
    });

    it("offers an explicit copy after an unacknowledged import is definitively gone", async () => {
        const file = samplePdf();
        const sent: Array<string | null> = [];
        const fetchMock = vi.fn(async (_url: string, options: RequestInit) => {
            sent.push(new Headers(options.headers).get("Idempotency-Key"));
            if (sent.length === 1) throw new TypeError("Connection lost");
            if (sent.length === 2) return Response.json(
                { detail: "This PDF import is no longer available.", error_code: "pdf_import_unavailable" },
                { status: 404 },
            );
            return pdfAccepted(copy);
        });
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.processPdf(file)).rejects.toThrow("Connection lost");
        await expect(api.processPdfCopy(file)).rejects.toThrow("Confirm the current upload");
        await expect(api.processPdf(file)).rejects.toMatchObject({ status: 404, code: "pdf_import_unavailable" });
        await expect(api.hasPdfUpload(file)).resolves.toBe(true);
        await expect(api.processPdf(file)).rejects.toMatchObject({ status: 404 });
        await expect(api.processPdfCopy(file)).resolves.toMatchObject({ content_id: copy });
        expect(sent).toHaveLength(3);
        expect(sent[1]).toBe(sent[0]);
        expect(sent[2]).not.toBe(sent[0]);
    });

    it("defers to an active submission from a cloned tab without queuing another POST", async () => {
        const sent = Promise.withResolvers<void>();
        const response = Promise.withResolvers<Response>();
        const locked = new Set<string>();
        const request = vi.fn(async (key: string, options: { ifAvailable: boolean }, callback: (lock: object | null) => unknown) => {
            expect(options.ifAvailable).toBe(true);
            if (locked.has(key)) return callback(null);
            locked.add(key);
            try { return await callback({}); }
            finally { locked.delete(key); }
        });
        vi.stubGlobal("navigator", { locks: { request } });
        const fetchMock = vi.fn(() => {
            sent.resolve();
            return response.promise;
        });
        vi.stubGlobal("fetch", fetchMock);
        const first = api.processPdf(samplePdf());
        await sent.promise;
        vi.resetModules();
        const { api: clonedTab } = await import("@/lib/api");
        await expect(clonedTab.processPdf(samplePdf())).rejects.toMatchObject({ status: 409 });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        response.resolve(pdfAccepted());
        await first;
        expect(request).toHaveBeenCalledTimes(2);
    });

    it("does not submit when the session changes while reading the file", async () => {
        const { storage } = installFixtureSession();
        const reading = Promise.withResolvers<ArrayBuffer>();
        const file = samplePdf();
        vi.spyOn(file, "arrayBuffer").mockReturnValue(reading.promise);
        const fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);
        const uploading = api.processPdf(file);
        storage.set("pocketprofessor.accessToken", fixtureToken(undefined, "different-user"));
        reading.resolve(new ArrayBuffer(0));
        await expect(uploading).rejects.toMatchObject({ status: 401 });
        expect(fetchMock).not.toHaveBeenCalled();
        expect(storage.size).toBe(1);
    });

    it("does not submit when the browser cannot retain the request ID", async () => {
        const { window } = installFixtureSession();
        vi.spyOn(window.sessionStorage, "setItem").mockImplementation(() => { throw new Error("Storage full"); });
        const fetchMock = vi.fn();
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.processPdf(samplePdf())).rejects.toThrow("save the PDF upload ID");
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it("shares one submission between overlapping retries of the same PDF", async () => {
        const response = Promise.withResolvers<Response>();
        const hashed = Promise.withResolvers<void>();
        const realDigest = crypto.subtle.digest.bind(crypto.subtle);
        let completedHashes = 0;
        using digest = vi.spyOn(crypto.subtle, "digest").mockImplementation(async (...args) => {
            const result = await realDigest(...args);
            if (++completedHashes === 4) hashed.resolve();
            return result;
        });
        const fetchMock = vi.fn(() => response.promise);
        vi.stubGlobal("fetch", fetchMock);
        const first = api.processPdf(samplePdf());
        const retry = api.processPdf(samplePdf());
        await hashed.promise;
        await new Promise<void>(setImmediate);

        expect(digest).toHaveBeenCalledTimes(4);
        expect(fetchMock).toHaveBeenCalledTimes(1);
        response.resolve(pdfAccepted());
        await expect(Promise.all([first, retry])).resolves.toEqual([
            { content_id: lesson, title: "Synthetic", status: "processing" },
            { content_id: lesson, title: "Synthetic", status: "processing" },
        ]);
    });

    it("uses a fresh ID only for an explicit separate copy or a different file", async () => {
        const fetchMock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>()
            .mockResolvedValueOnce(pdfAccepted())
            .mockResolvedValueOnce(pdfAccepted(copy))
            .mockResolvedValueOnce(pdfAccepted())
            .mockResolvedValueOnce(pdfAccepted("33333333-3333-3333-3333-333333333333"));
        vi.stubGlobal("fetch", fetchMock);
        await api.processPdf(samplePdf());
        await api.processPdfCopy(samplePdf());
        await api.resumePdf(lesson, samplePdf());
        await api.processPdf(samplePdf("different content"));
        const [original, separate, retry, different] = fetchMock.mock.calls.map(([, { headers }]) =>
            new Headers(headers).get("Idempotency-Key"));
        expect(retry).toBe(original);
        expect(new Set([original, separate, different]).size).toBe(3);
    });
});

describe("API client retries", () => {
    const mutations = [
        ["POST", () => api.generateFlashcards("material-1")],
        ["DELETE", () => api.deleteContent("material-1")],
    ] as const;

    it.each(mutations)("sends %s once when the server returns 503", async (method, call) => {
        const fetchMock = vi.fn(() => Promise.resolve(
            Response.json({ detail: "Try again" }, { status: 503 }),
        ));
        vi.stubGlobal("fetch", fetchMock);

        await expect(call()).rejects.toThrow("Try again");
        expect(fetchMock).toHaveBeenCalledExactlyOnceWith(expect.any(String), expect.objectContaining({ method }));
    });

    it.each(mutations)("sends %s once when the connection fails", async (method, call) => {
        const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
        vi.stubGlobal("fetch", fetchMock);

        await expect(call()).rejects.toThrow("Failed to fetch");
        expect(fetchMock).toHaveBeenCalledExactlyOnceWith(expect.any(String), expect.objectContaining({ method }));
    });

    it("retries a transient read and returns the recovered response", async () => {
        vi.useFakeTimers();
        const fetchMock = vi.fn()
            .mockResolvedValueOnce(Response.json({}, { status: 503 }))
            .mockResolvedValueOnce(Response.json({ contents: [] }));
        vi.stubGlobal("fetch", fetchMock);

        const result = expect(api.getContents()).resolves.toEqual({ contents: [] });
        await vi.runAllTimersAsync();
        await result;
        expect(fetchMock).toHaveBeenCalledTimes(2);
    });
});
