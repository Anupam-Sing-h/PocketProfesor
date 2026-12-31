import { vi } from "vitest";

export function fixtureToken(expiresAt = 2_000_000_000, subject = "fixture-user") {
    const payload = Buffer.from(JSON.stringify({ exp: expiresAt, sub: subject })).toString("base64url");
    return `test.${payload}.signature`;
}

export function installFixtureSession(token: string | null = fixtureToken()) {
    const storage = new Map<string, string>();
    if (token) storage.set("pocketprofessor.accessToken", token);
    const window = Object.assign(new EventTarget(), {
        sessionStorage: {
            getItem: (key: string) => storage.get(key) ?? null,
            setItem: (key: string, value: string) => storage.set(key, value),
            removeItem: (key: string) => storage.delete(key),
        },
        location: { replace: vi.fn() },
    });
    vi.stubGlobal("window", window);
    return { token, storage, window };
}
