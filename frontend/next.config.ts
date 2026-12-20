import { createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { NextConfig } from "next";
import { PHASE_PRODUCTION_SERVER } from "next/constants";
import { stagingSecret } from "./src/lib/staging-server";

// Browser settings are inlined at build time. Never serve a different profile's assets.
export default function config(phase: string): NextConfig {
    const staging = Boolean(stagingSecret());
    const publicSettings = [
        process.env.NEXT_PUBLIC_APP_MODE ?? "local",
        process.env.NEXT_PUBLIC_API_URL ?? "/api",
        process.env.NEXT_PUBLIC_SUPABASE_URL,
        process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
        process.env.NEXT_PUBLIC_STAGING_PDF_MIB,
    ];
    const digest = createHash("sha256").update(JSON.stringify(publicSettings)).digest("hex");
    if (phase === PHASE_PRODUCTION_SERVER) {
        const id = readFileSync(join(__dirname, ".next", "BUILD_ID"), "utf8").trim();
        if (!id.endsWith("-" + digest)) {
            throw new Error("Public settings differ from the build. Rebuild before starting.");
        }
    }
    return {
        generateBuildId: async () => randomUUID() + "-" + digest,
        headers: async () => staging ? [{
            source: "/:path*",
            headers: [{
                key: "Content-Security-Policy",
                value: "img-src 'self' data:; connect-src 'self' http://127.0.0.1:55431; frame-src 'none'; media-src 'none'",
            }],
        }] : [],
    };
}
