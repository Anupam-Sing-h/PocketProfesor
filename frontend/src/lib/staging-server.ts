// Used by next.config.ts and the server route handlers only.
const hostedAuth = "https://siyqanefdrhjfzrptqrp.supabase.co";
const hostedBackend = "https://pocketprofessor-staging-api.onrender.com";
const hostedProject = "prj_OgG8fO4K8Iv7HhTj6IXQmCM2ueph";

export function stagingSecret(): string | undefined {
    const mode = process.env.APP_MODE ?? "local";
    const publicMode = process.env.NEXT_PUBLIC_APP_MODE ?? "local";
    const secret = process.env.STAGING_PROXY_SECRET;
    const limit = process.env.NEXT_PUBLIC_STAGING_PDF_MIB;
    const auth = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const backend = process.env.BACKEND_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    const hosted = mode === "hosted-staging";
    const invalid = new Error("Unsafe staging configuration");
    if (mode !== publicMode || Boolean(process.env.VERCEL) !== hosted || process.env.RENDER) throw invalid;
    if (mode === "local") {
        if (secret || limit !== undefined || auth === "http://127.0.0.1:55431" || auth === hostedAuth ||
            backend === "http://127.0.0.1:8001" || backend === hostedBackend) throw invalid;
        return;
    }
    const targetsMatch = hosted
        ? process.env.VERCEL_PROJECT_ID === hostedProject &&
          process.env.VERCEL_PROJECT_PRODUCTION_URL === "pocketprofessor-staging.vercel.app" &&
          auth === hostedAuth && backend === hostedBackend && /^sb_publishable_[A-Za-z0-9_-]+$/.test(key ?? "")
        : mode === "synthetic-staging" && auth === "http://127.0.0.1:55431" &&
          backend === "http://127.0.0.1:8001" && key === "synthetic";
    const proxyEnv = Object.entries(process.env).some(([name, value]) =>
        !!value && /^(https?_proxy|all_proxy|node_use_env_proxy)$/i.test(name));
    const proxyFlag = [process.env.NODE_OPTIONS, ...process.execArgv]
        .some(value => /--use[-_]env[-_]proxy/i.test(value ?? ""));
    if (proxyEnv || proxyFlag || process.env.NEXT_TELEMETRY_DISABLED !== "1" ||
        !targetsMatch || !secret || !/^[0-9a-f]{64}$/.test(secret) ||
        new Set(secret).size < 8 || !/^[1-4]$/.test(limit ?? "4") ||
        process.env.NEXT_PUBLIC_API_URL !== "/api" || process.env.NODE_TLS_REJECT_UNAUTHORIZED === "0" ||
        process.env.VERCEL_AUTOMATION_BYPASS_SECRET ||
        process.env.SEEDED_DEMO === "1" || process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY ||
        process.env.SUPABASE_SERVICE_KEY || process.env.SUPABASE_SERVICE_ROLE_KEY ||
        process.env.USAGE_DATABASE_URL || process.env.YOUTUBE_COOKIES ||
        Object.keys(process.env).some(key => /^NEXT_PUBLIC_.*(SECRET|SERVICE_KEY|SERVICE_ROLE|DATABASE_URL|GEMINI|GOOGLE_API_KEY)/i.test(key))
    ) throw invalid;
    return secret;
}
