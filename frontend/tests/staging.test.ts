import { randomBytes } from "node:crypto";
import { beforeEach, expect, it, vi } from "vitest";
import { stagingSecret } from "@/lib/staging-server";

const secret = randomBytes(32).toString("hex");
const headers = { Authorization: "Bearer fixture", "X-Study-Proxy": "untrusted" };

beforeEach(() => {
    vi.resetModules();
    vi.stubEnv("APP_MODE", "synthetic-staging");
    vi.stubEnv("NEXT_PUBLIC_APP_MODE", "synthetic-staging");
    vi.stubEnv("STAGING_PROXY_SECRET", secret);
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://127.0.0.1:55431");
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "synthetic");
    vi.stubEnv("NEXT_PUBLIC_API_URL", "/api");
    vi.stubEnv("BACKEND_URL", "http://127.0.0.1:8001");
    vi.stubEnv("SEEDED_DEMO", "0");
    vi.stubEnv("NEXT_TELEMETRY_DISABLED", "1");
});

it.each([
    ["APP_MODE", "local"], ["NEXT_PUBLIC_APP_MODE", "local"], ["STAGING_PROXY_SECRET", ""],
    ["STAGING_PROXY_SECRET", "a".repeat(64)], ["NEXT_PUBLIC_STAGING_PDF_MIB", "5"],
    ["NEXT_PUBLIC_API_URL", "https://production.invalid"], ["BACKEND_URL", "https://production.invalid"],
    ["NEXT_PUBLIC_SUPABASE_URL", "https://production.invalid"], ["NEXT_PUBLIC_STAGING_PROXY_SECRET", "bad"],
    ["GEMINI_API_KEY", "bad"], ["SUPABASE_SERVICE_KEY", "bad"], ["VERCEL", "1"],
    ["http_proxy", "http://proxy.invalid"], ["HTTPS_PROXY", "http://proxy.invalid"],
    ["NEXT_TELEMETRY_DISABLED", "0"],
    ["ALL_PROXY", "http://proxy.invalid"], ["NODE_USE_ENV_PROXY", "1"], ["NODE_OPTIONS", "--use-env-proxy"],
])("rejects an unsafe %s before sending credentials", async (name, value) => {
    vi.stubEnv(name, value);
    expect(stagingSecret).toThrow();
    const upstream = vi.fn();
    vi.stubGlobal("fetch", upstream);
    const { GET } = await import("@/app/api/contents/route");
    expect((await GET(new Request("http://localhost/api/contents", { headers }))).status).toBe(503);
    expect(upstream).not.toHaveBeenCalled();
});

it("overwrites a caller header only on the API hop and strips it from the reply", async () => {
    const upstream = vi.fn().mockResolvedValue(Response.json({}, { headers: { "X-Study-Proxy": secret } }));
    vi.stubGlobal("fetch", upstream);
    const { GET } = await import("@/app/api/contents/route");
    const response = await GET(new Request("http://localhost/api/contents", { headers }));
    expect(response.status).toBe(200);
    const [url, options] = upstream.mock.calls[0];
    expect(url).toBe("http://127.0.0.1:8001/contents");
    expect(options.headers.get("X-Study-Proxy") === secret).toBe(true);
    expect(options.headers.get("Authorization")).toBe(headers.Authorization);
    expect(options.redirect).toBe("error");
    expect(response.headers.has("X-Study-Proxy")).toBe(false);
});

it("refuses external video and applies the lower configured PDF cap", async () => {
    vi.stubEnv("NEXT_PUBLIC_STAGING_PDF_MIB", "2");
    const upstream = vi.fn().mockResolvedValue(Response.json({ id: "a", role: "authenticated" }));
    vi.stubGlobal("fetch", upstream);
    const { POST: video } = await import("@/app/api/process-video/route");
    expect((await video(new Request("http://localhost/api", { headers, method: "POST" }))).status).toBe(403);
    expect(upstream).not.toHaveBeenCalled();
    const { POST: pdf } = await import("@/app/api/process-pdf/route");
    const body = new FormData();
    body.set("file", new File([new Uint8Array(2 * 1024 ** 2 + 1)], "sample.pdf"));
    expect((await pdf(new Request("http://localhost/api", { headers, body, method: "POST" }))).status).toBe(413);
    expect(upstream).toHaveBeenCalledTimes(1);
    expect(new Headers(upstream.mock.calls[0][1].headers).has("X-Study-Proxy")).toBe(false);
});
