"use client";

import { Fragment, useLayoutEffect, useState, useSyncExternalStore, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
    accessTokenExpiresAt,
    clearExpiredSession,
    getAccessToken,
    getSessionNotice,
    signIn,
    subscribeToSession,
} from "@/lib/session";

export function SessionGate({ children }: { children: ReactNode }) {
    const token = useSyncExternalStore(subscribeToSession, getAccessToken, () => null);
    const notice = useSyncExternalStore(subscribeToSession, getSessionNotice, () => null);

    useLayoutEffect(() => {
        clearExpiredSession();
        const timer = token ? window.setTimeout(clearExpiredSession, Math.max(0, accessTokenExpiresAt(token) - Date.now())) : undefined;

        // Hide the document before the browser can save a back/forward cache snapshot.
        const hide = () => { document.body.hidden = true; };
        const restore = (event: PageTransitionEvent) => {
            if (event.persisted && (token || getAccessToken())) {
                // A private page snapshot can contain a lesson deleted since it was saved.
                clearExpiredSession();
                window.location.reload();
                return;
            }
            document.body.hidden = false;
        };
        window.addEventListener("pagehide", hide);
        window.addEventListener("pageshow", restore);
        document.addEventListener("visibilitychange", clearExpiredSession);
        return () => {
            window.clearTimeout(timer);
            window.removeEventListener("pagehide", hide);
            window.removeEventListener("pageshow", restore);
            document.removeEventListener("visibilitychange", clearExpiredSession);
            if (token) toast.dismiss();
        };
    }, [token]);

    return token ? <Fragment key={token}>{children}</Fragment> : <SignIn notice={notice} />;
}

function SignIn({ notice }: { notice: ReturnType<typeof getSessionNotice> }) {
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (pending) return;
        const form = new FormData(event.currentTarget);
        setError("");
        setPending(true);
        try {
            await signIn(String(form.get("email")), String(form.get("password")));
        } catch (error) {
            setError(error instanceof Error ? error.message : "Sign-in is unavailable.");
            setPending(false);
        }
    }

    return (
        <main className="grid min-h-svh place-items-center p-6">
            <Card className="glass w-full max-w-sm">
                <CardHeader>
                    <CardTitle className="text-xl">Sign in to PocketProfesor</CardTitle>
                </CardHeader>
                <CardContent>
                    {notice && (
                        <p id="session-notice" role="alert" className="mb-4 text-sm text-muted-foreground">
                            {notice === "expired" ? "Your session expired." : "Your session ended."} Sign in again to continue.
                            {" "}If you were uploading a PDF, reselect the original file in this tab after signing in.
                        </p>
                    )}
                    <form className="space-y-4" onSubmit={submit} aria-describedby={notice ? "session-notice" : undefined}>
                        <div className="space-y-2">
                            <Label htmlFor="email">Email</Label>
                            <Input id="email" name="email" type="email" autoComplete="username" required />
                        </div>
                        <div className="space-y-2">
                            <Label htmlFor="password">Password</Label>
                            <Input id="password" name="password" type="password" autoComplete="current-password" required />
                        </div>
                        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
                        <Button type="submit" className="w-full" disabled={pending}>
                            {pending ? "Signing in…" : "Sign in"}
                        </Button>
                    </form>
                </CardContent>
            </Card>
        </main>
    );
}
