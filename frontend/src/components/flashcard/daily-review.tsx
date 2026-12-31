"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, BookOpen, CalendarClock, CheckCircle2, Download } from "lucide-react";
import { FlipCard } from "@/components/flashcard/flip-card";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import type { ReviewQueue, ReviewRating, ReviewRequest } from "@/types";

const ratings = [
    { value: "again", label: "Again", hint: "I forgot it", key: "1" },
    { value: "hard", label: "Hard", hint: "I struggled", key: "2" },
    { value: "good", label: "Good", hint: "I recalled it", key: "3" },
    { value: "easy", label: "Easy", hint: "It came to mind easily", key: "4" },
] as const;

function displayTime(timestamp: string) {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" })
        .format(new Date(timestamp));
}

export function DailyReview({ contentId }: { contentId?: string }) {
    const [queue, setQueue] = useState<ReviewQueue | null>(null);
    const [revision, setRevision] = useState(0);
    const [loadFailed, setLoadFailed] = useState(false);
    const [revealed, setRevealed] = useState(false);
    const [saving, setSaving] = useState(false);
    const [saveFailed, setSaveFailed] = useState(false);
    const [announcement, setAnnouncement] = useState("");
    const [exporting, setExporting] = useState(false);
    const attempt = useRef<ReviewRequest | null>(null);
    const inFlight = useRef(false);
    const focusNext = useRef(false);
    const flipButton = useRef<HTMLButtonElement>(null);
    const emptyHeading = useRef<HTMLHeadingElement>(null);
    const retryButton = useRef<HTMLButtonElement>(null);

    const card = queue?.cards[0];

    useEffect(() => {
        const request = new AbortController();
        void api.getReviewQueue(contentId, request.signal).then(result => {
            if (!request.signal.aborted) setQueue(result);
        }).catch(() => {
            if (!request.signal.aborted) setLoadFailed(true);
        });
        return () => request.abort();
    }, [contentId, revision]);

    useEffect(() => {
        if (saveFailed || (focusNext.current && loadFailed)) {
            retryButton.current?.focus();
        } else if (focusNext.current && queue) {
            (flipButton.current ?? emptyHeading.current)?.focus();
            focusNext.current = false;
        }
    }, [loadFailed, queue, saveFailed]);

    useEffect(() => {
        if (!queue?.next_due_at || card) return;
        const delay = Date.parse(queue.next_due_at) - Date.parse(queue.checked_at);
        const timer = window.setTimeout(() => setRevision(value => value + 1),
            Math.min(Math.max(delay + 500, 500), 2_147_000_000));
        return () => window.clearTimeout(timer);
    }, [card, queue]);

    function refresh() {
        focusNext.current = true;
        setRevealed(false);
        setQueue(null);
        setLoadFailed(false);
        setRevision(value => value + 1);
    }

    async function downloadHistory() {
        setExporting(true);
        setAnnouncement("");
        try {
            const history = await api.getReviewHistory();
            const url = URL.createObjectURL(new Blob([JSON.stringify(history, null, 2)], { type: "application/json" }));
            const link = document.createElement("a");
            link.href = url;
            link.download = "flashcard-review-history.json";
            document.body.append(link);
            link.click();
            link.remove();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
            setAnnouncement("Review history download started.");
        } catch {
            setAnnouncement("Could not download review history. Try again.");
        } finally {
            setExporting(false);
        }
    }

    async function save(rating?: ReviewRating) {
        if (!card || !revealed || inFlight.current || (!attempt.current && !rating)) return;
        if (!attempt.current && rating) {
            attempt.current = {
                content_id: card.content_id, stable_card_id: card.stable_card_id, version_id: card.version_id,
                rating, request_id: crypto.randomUUID(),
            };
        }
        if (!attempt.current) return;

        inFlight.current = true;
        setSaving(true);
        setSaveFailed(false);
        try {
            const receipt = await api.rateFlashcard(attempt.current);
            const choice = ratings.find(item => item.value === receipt.rating)?.label;
            setAnnouncement(`${choice} saved. This card returns ${displayTime(receipt.due_at)}.`);
            attempt.current = null;
            refresh();
        } catch (error) {
            if (error instanceof ApiError && (error.status === 404 || error.status === 409)) {
                setAnnouncement("This card changed or was removed.");
                attempt.current = null;
                refresh();
            } else {
                setSaveFailed(true);
            }
        } finally {
            inFlight.current = false;
            setSaving(false);
        }
    }

    return (
        <div className="mx-auto max-w-5xl space-y-6 px-1 pb-12 pt-4 sm:px-4 sm:pt-8">
            <header className="space-y-3">
                <Button asChild variant="ghost" className="-ml-3 min-h-11 text-muted-foreground">
                    <Link href={contentId ? `/study/${contentId}/flashcards` : "/"}>
                        <ArrowLeft className="size-4" aria-hidden="true" /> {contentId ? "Flashcards" : "Home"}
                    </Link>
                </Button>
                <div className="flex flex-wrap items-end justify-between gap-3 border-b pb-5">
                    <div>
                        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Daily review</h1>
                        <p className="mt-2 text-sm text-muted-foreground">
                            {contentId ? "This lesson’s flashcards" : "Flashcards from your lessons"}
                        </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                        {queue && <span className="rounded-full border bg-muted px-3 py-1.5 text-sm font-medium tabular-nums">
                            {queue.due_count} due now
                        </span>}
                        {!contentId && <Button variant="outline" className="min-h-11" disabled={exporting} onClick={downloadHistory}>
                            <Download className="size-4" aria-hidden="true" />
                            {exporting ? "Downloading…" : "Download review history"}
                        </Button>}
                    </div>
                </div>
            </header>

            <p role="status" className={announcement ? "rounded-lg border bg-muted/50 px-4 py-3 text-sm" : "sr-only"}>
                {announcement}
            </p>

            {loadFailed ? (
                <section className="space-y-3 rounded-xl border p-5">
                    <p role="alert">Could not load the review queue.</p>
                    <Button ref={retryButton} onClick={refresh}>Retry loading</Button>
                </section>
            ) : !queue ? (
                <p role="status" className="py-8 text-muted-foreground">Loading reviews…</p>
            ) : !card ? (
                <section className="space-y-4 rounded-2xl border bg-card p-5 sm:p-8">
                    <CheckCircle2 className="size-7 text-primary" aria-hidden="true" />
                    <h2 ref={emptyHeading} tabIndex={-1} className="text-xl font-semibold">You’re caught up</h2>
                    <p className="text-sm text-muted-foreground">
                        {queue.next_due_at ? <>Next review <time dateTime={queue.next_due_at}>{displayTime(queue.next_due_at)}</time>.</> :
                            "Generate flashcards in a lesson to start reviewing."}
                    </p>
                    <div className="flex flex-wrap gap-2">
                        <Button asChild className="min-h-11"><Link href={contentId ? `/study/${contentId}/flashcards` : "/library"}>
                            {contentId ? "Open flashcards" : "Browse library"}
                        </Link></Button>
                        {queue.next_due_at && <Button variant="outline" className="min-h-11" onClick={refresh}>Check again</Button>}
                    </div>
                </section>
            ) : (
                <section aria-label="Current review card"
                    className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_14rem]"
                    onKeyDown={event => {
                        if (!revealed || saving || saveFailed || event.repeat || event.altKey || event.ctrlKey || event.metaKey) return;
                        const choice = ratings.find(item => item.key === event.key);
                        if (choice) {
                            event.preventDefault();
                            void save(choice.value);
                        }
                    }}>
                    <div className="min-w-0 space-y-4">
                        <FlipCard ref={flipButton} flashcard={card} isFlipped={revealed} aria-keyshortcuts="Space Enter"
                            aria-disabled={saving || saveFailed}
                            onClick={() => { if (!inFlight.current && !attempt.current) setRevealed(value => !value); }}
                            onKeyDown={event => {
                                if (event.repeat && (event.key === "Enter" || event.key === " ")) event.preventDefault();
                            }} />
                        {saveFailed ? (
                            <div className="space-y-3 rounded-xl border p-4">
                                <p role="alert">Could not confirm the rating. Retry to check or save it.</p>
                                <Button ref={retryButton} onClick={() => void save()}>Retry rating</Button>
                            </div>
                        ) : revealed ? (
                            <div role="group" aria-label="Rate your recall" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                                {ratings.map(choice => (
                                    <Button key={choice.value} variant={choice.value === "good" ? "default" : "outline"}
                                        aria-keyshortcuts={choice.key} aria-disabled={saving}
                                        className="h-auto min-h-16 justify-between gap-1 px-3 py-2 text-left whitespace-normal"
                                        onClick={() => void save(choice.value)}>
                                        <span className="min-w-0">
                                            <span className="block">{choice.label}</span>
                                            <span className="block text-xs font-normal leading-tight">{choice.hint}</span>
                                        </span>
                                        <kbd aria-hidden="true" className="rounded border border-current px-1 text-[11px]">{choice.key}</kbd>
                                    </Button>
                                ))}
                            </div>
                        ) : <p className="text-sm text-muted-foreground">Try to recall the answer, then reveal it to rate your recall.</p>}
                        {saving && <p role="status" className="text-sm text-muted-foreground">Saving rating…</p>}
                    </div>

                    <aside className="space-y-3 rounded-xl border bg-card p-4">
                        <p className="flex items-center gap-2 text-sm font-medium">
                            <CalendarClock className="size-4 text-primary" aria-hidden="true" />
                            {card.due_at ? "Scheduled review" : "New card"}
                        </p>
                        <Button variant="link" asChild className="h-auto min-h-11 max-w-full justify-start whitespace-normal px-0 text-left">
                            <Link href={`/study/${card.content_id}#lesson-source`}>
                                <BookOpen className="size-4 shrink-0" aria-hidden="true" />
                                <span className="[overflow-wrap:anywhere]">Source lesson: {card.lesson_title}</span>
                            </Link>
                        </Button>
                    </aside>
                </section>
            )}
        </div>
    );
}
