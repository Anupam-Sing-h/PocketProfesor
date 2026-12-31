import { beforeEach, expect, it, vi } from "vitest";
import { api } from "../src/lib/api";
import { installFixtureSession } from "./session-fixture";

beforeEach(() => {
    installFixtureSession();
});

async function read(events: string) {
    vi.stubGlobal("fetch", async () => new Response(events));
    const chunks = [];
    for await (const item of api.chat("doc", "question", "session", "request")) {
        chunks.push(item);
    }
    return chunks;
}

const part = 'data: {"type":"chunk","content":"hello"}\r\n\r\n';

it("requires a complete terminal event before accepting a reply", async () => {
    await expect(read(part)).rejects.toThrow("interrupted");
    await expect(read(part + "data: [DONE]\n\n")).rejects.toThrow();
    await expect(read(part + 'data: {"type":"done"}\n\n')).resolves.toEqual([
        { type: "chunk", content: "hello" },
    ]);
});
