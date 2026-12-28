import { expect, it, vi } from "vitest";
import { clearExpiredSession, getAccessToken, getSessionNotice, signIn, signOut, subscribeToSession } from "@/lib/session";
import { fixtureToken, installFixtureSession } from "./session-fixture";

it("stores only the access token and clears the expiry notice after password sign-in", async () => {
    const { storage } = installFixtureSession(fixtureToken(1));
    clearExpiredSession();
    expect(getSessionNotice()).toBe("expired");
    const token = fixtureToken();
    const send = vi.fn().mockResolvedValue(Response.json({ access_token: token, refresh_token: "unused", user: {} }));
    vi.stubGlobal("fetch", send);
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://localhost:54321");
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "fixture-anon");

    await signIn("fixture@example.invalid", "fixture-password");

    expect(getAccessToken()).toBe(token);
    expect(getSessionNotice()).toBeNull();
    expect([...storage.values()]).toEqual([token]);
    expect(String(send.mock.calls[0][0])).toBe("http://localhost:54321/auth/v1/token?grant_type=password");
});

it("clears expired access tokens, leaves the expiry notice, and notifies subscribers", () => {
    installFixtureSession(fixtureToken(1));
    const listener = vi.fn();
    const unsubscribe = subscribeToSession(listener);

    expect(getAccessToken()).toBeNull();
    clearExpiredSession();

    expect(getAccessToken()).toBeNull();
    expect(getSessionNotice()).toBe("expired");
    clearExpiredSession();
    expect(getSessionNotice()).toBe("expired");
    expect(listener).toHaveBeenCalledTimes(1);
    unsubscribe();
});

it("clears the browser session before signing out upstream", () => {
    const { storage, window } = installFixtureSession();
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "http://localhost:54321");
    vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "fixture-anon");
    const send = vi.fn(() => {
        expect(storage.size).toBe(0);
        return Promise.resolve(new Response(null, { status: 204 }));
    });
    vi.stubGlobal("fetch", send);

    signOut();

    expect(send).toHaveBeenCalledTimes(1);
    expect(window.location.replace).toHaveBeenCalledWith("/");
    expect(getSessionNotice()).toBeNull();
});
