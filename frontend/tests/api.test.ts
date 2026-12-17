import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";

afterEach(() => {
    vi.useRealTimers();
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
