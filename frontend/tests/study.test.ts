import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { installFixtureSession } from "./session-fixture";

beforeEach(() => {
    installFixtureSession();
});

it("stops polling when the document is missing", async () => {
    const { pollContent } = await import("@/hooks/use-content-status");
    vi.useFakeTimers();
    const publish = vi.fn();
    const send = vi.fn(() => Promise.resolve(Response.json({}, {status: 404})));
    vi.stubGlobal("fetch", send);
    const stop = pollContent("missing", publish);
    try {
        await vi.advanceTimersByTimeAsync(6500);
        expect(send).toHaveBeenCalledTimes(1);
        expect(publish).toHaveBeenCalledWith("missing");
    } finally {
        stop();
        vi.useRealTimers();
        vi.unstubAllGlobals();
    }
});

it("submits the last selection on the same version and request after a lost response", async () => {
    const send = vi.fn().mockRejectedValueOnce(new TypeError("offline"))
        .mockResolvedValueOnce(Response.json({score: 1}));
    vi.stubGlobal("fetch", send);
    const submit = () => api.evaluateQuiz("lesson", {42: "B. Y"}, "version", "attempt");
    await expect(submit()).rejects.toThrow("offline");
    await expect(submit()).resolves.toEqual({score: 1});
    for (const [, options] of send.mock.calls) {
        expect(JSON.parse(options.body)).toEqual({
            content_id: "lesson", answers: {"42": "B. Y"}, version_id: "version", request_id: "attempt"
        });
    }
});

it("leaves taps and vertical scroll alone, and recognizes horizontal swipes", async () => {
    const { swipeDistance } = await import("@/hooks/use-swipe");
    const start = { clientX: 180, clientY: 20 };
    expect(swipeDistance(start, start)).toBe(0);
    expect(swipeDistance(start, { clientX: 80, clientY: 200 })).toBe(0);
    expect(swipeDistance(start, { clientX: 80, clientY: 25 })).toBe(100);
    expect(swipeDistance(start, { clientX: 280, clientY: 25 })).toBe(-100);
});

it("waits for each poll, recovers after an outage and stops at ready", async () => {
    const { pollContent } = await import("@/hooks/use-content-status");
    vi.useFakeTimers();
    const publish = vi.fn();
    const delayed = Promise.withResolvers<Response>();
    const send = vi.fn().mockReturnValueOnce(delayed.promise)
        .mockRejectedValueOnce(new TypeError("offline"))
        .mockResolvedValueOnce(Response.json({content: {status: "ready"}}));
    vi.stubGlobal("fetch", send);
    const stop = pollContent("lesson", publish);
    try {
        await vi.advanceTimersByTimeAsync(15_000);
        expect(send).toHaveBeenCalledTimes(1);
        delayed.resolve(Response.json({content: {status: "processing"}}));
        await vi.advanceTimersByTimeAsync(310_000);
        expect(publish.mock.calls.map(([status]) => status)).toEqual(["processing", "unavailable", "ready"]);
        expect(send).toHaveBeenCalledTimes(3);
    } finally {
        stop();
        vi.useRealTimers();
    }
});
