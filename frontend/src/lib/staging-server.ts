// Used by next.config.ts and the server route handlers only.
export function stagingSecret(): string | undefined {
    const mode = process.env.APP_MODE ?? "local";
    const publicMode = process.env.NEXT_PUBLIC_APP_MODE ?? "local";
    const secret = process.env.STAGING_PROXY_SECRET;
    const limit = process.env.NEXT_PUBLIC_STAGING_PDF_MIB;
    const auth = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const backend = process.env.BACKEND_URL;
    const invalid = new Error("Unsafe staging configuration");
    if (mode !== publicMode || process.env.VERCEL || process.env.RENDER) throw invalid;
    if (mode === "local") {
        if (secret || limit !== undefined || auth === "http://127.0.0.1:55431" ||
            backend === "http://127.0.0.1:8001") throw invalid;
        return;
    }
    const proxyEnv = Object.entries(process.env).some(([name, value]) =>
        !!value && /^(https?_proxy|all_proxy|node_use_env_proxy)$/i.test(name));
    const proxyFlag = [process.env.NODE_OPTIONS, ...process.execArgv]
        .some(value => /--use[-_]env[-_]proxy/i.test(value ?? ""));
    if (proxyEnv || proxyFlag || process.env.NEXT_TELEMETRY_DISABLED !== "1" ||
        mode !== "synthetic-staging" || !secret || !/^[0-9a-f]{64}$/.test(secret) ||
        new Set(secret).size < 8 || !/^[1-4]$/.test(limit ?? "4") ||
        process.env.NEXT_PUBLIC_API_URL !== "/api" || auth !== "http://127.0.0.1:55431" ||
        process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY !== "synthetic" || backend !== "http://127.0.0.1:8001" ||
        process.env.SEEDED_DEMO === "1" || process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY ||
        process.env.SUPABASE_SERVICE_KEY || process.env.SUPABASE_SERVICE_ROLE_KEY ||
        process.env.USAGE_DATABASE_URL || process.env.YOUTUBE_COOKIES ||
        Object.keys(process.env).some(key => /^NEXT_PUBLIC_.*(SECRET|SERVICE_KEY|SERVICE_ROLE|DATABASE_URL|GEMINI|GOOGLE_API_KEY)/i.test(key))
    ) throw invalid;
    return secret;
}
