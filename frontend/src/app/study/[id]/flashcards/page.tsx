"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { BookOpen, CalendarClock, ChevronLeft, ChevronRight, RotateCcw, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { PageLoading } from "@/components/ui/page-loading";
import { FlipCard } from "@/components/flashcard/flip-card";
import { useGeneration } from "@/hooks/use-generation";
import { api, ApiError } from "@/lib/api";
import { useSwipe } from "@/hooks/use-swipe";
import type { Flashcard } from "@/types";

export default function FlashcardsPage() {
    const contentId = useParams<{id: string}>().id;
    return <Deck key={contentId} contentId={contentId} />;
}

function Deck({ contentId }: { contentId: string }) {
    const router = useRouter();
    const [loadFailed, setLoadFailed] = useState(false);
    const [flashcards, setFlashcards] = useState<Flashcard[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [currentIndex, setCurrentIndex] = useState(0);
    const [isFlipped, setIsFlipped] = useState(false);
    const card = useRef<HTMLButtonElement>(null);
    const focusCard = useRef(false);

    useEffect(() => {
        let active = true;
        api.getFlashcards(contentId).then(data => {
            if (active) setFlashcards(data.flashcards);
        }).catch(error => {
            if (active && !(error instanceof ApiError && error.status === 404)) setLoadFailed(true);
        }).finally(() => {
            if (active) setIsLoading(false);
        });
        return () => { active = false; };
    }, [contentId]);

    const { pending: isGenerating, run: handleGenerate, error: generationError } = useGeneration(
        id => api.generateFlashcards(contentId, id),
        data => {
            setFlashcards(data.flashcards);
            setCurrentIndex(0);
            setIsFlipped(false);
            focusCard.current = true;
        },
        true,
    );

    useEffect(() => {
        if (!focusCard.current) return;
        card.current?.focus();
        focusCard.current = false;
    }, [flashcards]);

    function move(delta: number) {
        const next = currentIndex + delta;
        if (next < 0 || next >= flashcards.length) return;
        setIsFlipped(false);
        setCurrentIndex(next);
    }

    const handleNext = () => move(1);
    const handlePrev = () => move(-1);
    const gestures = useSwipe(handleNext, handlePrev, flashcards);

    if (loadFailed) return <p role="alert">Flashcards unavailable. <Button onClick={() => location.reload()}>Retry</Button></p>;
    if (isLoading) {
        return <PageLoading count={1} />;
    }

    if (flashcards.length === 0) {
        return (
            <div className="mx-auto max-w-3xl space-y-6 pt-6 px-4">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" aria-label="Back to study dashboard" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <h1 className="text-3xl font-bold tracking-tight">Flashcards</h1>
                </div>

                <div className="flex flex-col items-center justify-center py-12 sm:py-24 text-center glass rounded-2xl border-dashed border-2 px-4 sm:px-8">
                    <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-primary/10 mb-6 text-primary">
                        <BookOpen className="h-10 w-10" />
                    </div>
                    <h2 className="text-2xl font-semibold mb-2">No flashcards yet</h2>
                    <p className="mt-2 text-muted-foreground max-w-md mb-8">
                        Flashcards haven&apos;t been generated for this content yet. Click &quot;Generate&quot; to create a deck.
                    </p>
                    <Button onClick={handleGenerate} aria-disabled={isGenerating} size="lg">
                        {isGenerating ? "Generating..." : generationError ? "Retry generation" : "Generate Flashcards"}
                    </Button>
                    {generationError && <p role="alert" className="mt-3 text-sm">Could not confirm generation. {generationError}</p>}
                </div>
            </div>
        );
    }

    const progress = ((currentIndex + 1) / flashcards.length) * 100;

    return (
        <div className="mx-auto max-w-4xl space-y-8 pt-6 px-4 pb-12">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" aria-label="Back to study dashboard" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Browse flashcards</h1>
                        <p role="status" className="text-sm text-muted-foreground mt-1">
                            Card {currentIndex + 1} of {flashcards.length}
                            <span className="sr-only">
                                {isFlipped ? `. Answer. ${flashcards[currentIndex].back}` : `. Question. ${flashcards[currentIndex].front}`}
                            </span>
                        </p>
                    </div>
                </div>
                <div className="flex flex-wrap gap-2">
                    <Button asChild className="min-h-11">
                        <Link href={`/review/${contentId}`}><CalendarClock className="size-4" aria-hidden="true" /> Review due cards</Link>
                    </Button>
                    <Button variant="outline" onClick={handleGenerate} aria-disabled={isGenerating} className="min-h-11">
                        <RotateCcw className="size-4" aria-hidden="true" />
                        {isGenerating ? "Regenerating..." : generationError ? "Retry generation" : "Regenerate"}
                    </Button>
                </div>
            </div>

            {generationError && <p role="alert" className="text-sm">Could not confirm generation. {generationError}</p>}
            <Progress value={progress} aria-label="Flashcard position" aria-valuetext={`Card ${currentIndex + 1} of ${flashcards.length}`} className="h-2" />

            <div className="flex flex-col items-center justify-center">
                <FlipCard
                    {...gestures}
                    ref={card}
                    flashcard={flashcards[currentIndex]}
                    isFlipped={isFlipped}
                    onClick={() => setIsFlipped(flipped => !flipped)}
                    onKeyDown={event => {
                        if (event.altKey || event.ctrlKey || event.metaKey) return;
                        if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
                            event.preventDefault();
                            move(event.key === "ArrowRight" ? 1 : -1);
                        }
                        if (event.key === "Enter" && event.repeat) event.preventDefault();
                    }}
                />

                <div className="mt-6 w-full sm:max-w-sm grid grid-cols-2 gap-3">
                    <Button
                        variant="outline"
                        size="lg"
                        onClick={handlePrev}
                        aria-disabled={currentIndex === 0}
                        className="h-12 min-w-0 px-2 aria-disabled:opacity-50"
                    >
                        <ChevronLeft className="size-4" />
                        Previous
                    </Button>

                    <Button
                        size="lg"
                        onClick={handleNext}
                        aria-disabled={currentIndex === flashcards.length - 1}
                        className="h-12 min-w-0 px-2 aria-disabled:opacity-50"
                    >
                        Next
                        <ChevronRight className="size-4" />
                    </Button>
                </div>

                <div className="mt-8 text-sm text-muted-foreground hidden md:flex items-center gap-6">
                    <span className="flex items-center gap-1"><kbd className="px-2 py-1 bg-muted rounded-md text-xs font-mono">←</kbd> Previous</span>
                    <span className="flex items-center gap-1"><kbd className="px-2 py-1 bg-muted rounded-md text-xs border font-mono w-16 text-center">Space</kbd> Flip</span>
                    <span className="flex items-center gap-1">Next <kbd className="px-2 py-1 bg-muted rounded-md text-xs font-mono">→</kbd></span>
                </div>
            </div>
        </div>
    );
}
