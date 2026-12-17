import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { fixtureToken, installFixtureSession } from "./session-fixture";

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
        const { storage } = installFixtureSession();
        const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 401 }));
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.getContents()).rejects.toMatchObject({ status: 401 });
        await expect(api.getContents()).rejects.toMatchObject({ status: 401 });
        expect(storage.size).toBe(0);
        expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    it("shows rate limits and sends a different UUID on each import", async () => {
        const fetchMock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>()
            .mockImplementation(async () => new Response(null, { status: 429, headers: { "Retry-After": "15" } }));
        vi.stubGlobal("fetch", fetchMock);

        await expect(api.processVideo("https://youtu.be/abcdefghijk")).rejects.toMatchObject({
            status: 429, message: "Usage limit reached. Please try again in 15 seconds.",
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
