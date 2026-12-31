const tokenKey = "pocketprofessor.accessToken";
const noticeKey = "pocketprofessor.sessionNotice";
const sessionEvent = "pocketprofessor:session";

export const signInRequired = "Please sign in to continue.";

function tokenClaims(token: string): { exp?: number; iss?: string; sub?: string } {
    try {
        const payload = token.split(".")[1];
        return JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/"))) ?? {};
    } catch {
        return {};
    }
}

export function accessTokenExpiresAt(token: string): number {
    const { exp } = tokenClaims(token);
    return typeof exp === "number" && Number.isSafeInteger(exp) ? exp * 1000 : 0;
}

export function localSessionOwner(token: string): string | null {
    const { iss, sub } = tokenClaims(token);
    // Use the token claims only to scope local browser state. The server verifies the bearer.
    return typeof sub === "string" && sub ? JSON.stringify([typeof iss === "string" ? iss : null, sub]) : null;
}

function storedToken() {
    return typeof window === "undefined" ? null : window.sessionStorage.getItem(tokenKey);
}

export function getAccessToken() {
    const token = storedToken();
    return token && accessTokenExpiresAt(token) > Date.now() ? token : null;
}

export function getSessionNotice() {
    const notice = typeof window === "undefined" ? null : window.sessionStorage.getItem(noticeKey);
    return notice === "expired" || notice === "ended" ? notice : null;
}

export function subscribeToSession(listener: () => void) {
    window.addEventListener(sessionEvent, listener);
    return () => window.removeEventListener(sessionEvent, listener);
}

export function clearSession(expectedToken: string, notice?: "expired" | "ended") {
    if (storedToken() !== expectedToken) return;
    window.sessionStorage.removeItem(tokenKey);
    if (notice) window.sessionStorage.setItem(noticeKey, notice);
    else window.sessionStorage.removeItem(noticeKey);
    window.dispatchEvent(new Event(sessionEvent));
}

export function clearExpiredSession() {
    const token = storedToken();
    if (token && !getAccessToken()) clearSession(token, "expired");
}

export async function signIn(email: string, password: string) {
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    if (!url || !key) throw new Error("Sign-in is unavailable.");
    const response = await fetch(new URL("/auth/v1/token?grant_type=password", url), {
        method: "POST",
        headers: { apikey: key, "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
    });
    if (!response.ok) {
        if (response.status === 429) throw new Error("Too many sign-in attempts. Please try again later.");
        if (response.status === 400 || response.status === 401) throw new Error("Check your email and password.");
        throw new Error("Sign-in is unavailable.");
    }
    const { access_token: token } = await response.json();
    if (typeof token !== "string" || accessTokenExpiresAt(token) <= Date.now()) {
        throw new Error("Sign-in is unavailable.");
    }
    window.sessionStorage.setItem(tokenKey, token);
    window.sessionStorage.removeItem(noticeKey);
    window.dispatchEvent(new Event(sessionEvent));
}

export function signOut() {
    const token = getAccessToken();
    const stored = storedToken();
    if (stored) clearSession(stored);
    else window.sessionStorage.removeItem(noticeKey);
    if (token) {
        const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
        const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
        if (url && key) {
            void fetch(new URL("/auth/v1/logout?scope=local", url), {
                method: "POST",
                headers: { apikey: key, Authorization: `Bearer ${token}` },
                credentials: "omit",
                redirect: "error",
                keepalive: true,
            }).catch(() => undefined);
        }
    }
    window.location.replace("/");
}
