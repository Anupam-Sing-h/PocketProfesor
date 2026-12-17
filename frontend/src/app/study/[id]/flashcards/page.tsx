"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { BookOpen, ChevronLeft, ChevronRight, RotateCcw, ArrowLeft } from "lucide-react";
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

    const { pending: isGenerating, run: handleGenerate } = useGeneration(
        id => api.generateFlashcards(contentId, id),
        data => {
            setFlashcards(data.flashcards);
            setCurrentIndex(0);
            setIsFlipped(false);
        }
    );

    function move(delta: number) {
        setIsFlipped(false);
        setCurrentIndex(index => Math.max(0, Math.min(index + delta, flashcards.length - 1)));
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
                    <Button variant="ghost" size="icon" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <h1 className="text-3xl font-bold tracking-tight">Flashcards</h1>
                </div>

                <div className="flex flex-col items-center justify-center py-24 text-center glass rounded-2xl border-dashed border-2 p-8">
                    <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-primary/10 mb-6 text-primary">
                        <BookOpen className="h-10 w-10" />
                    </div>
                    <h2 className="text-2xl font-semibold mb-2">No flashcards yet</h2>
                    <p className="mt-2 text-muted-foreground max-w-md mb-8">
                        Flashcards haven&apos;t been generated for this content yet. Click &quot;Generate&quot; to create a deck.
                    </p>
                    <Button onClick={handleGenerate} disabled={isGenerating} size="lg">
                        {isGenerating ? "Generating..." : "Generate Flashcards"}
                    </Button>
                </div>
            </div>
        );
    }

    const progress = ((currentIndex + 1) / flashcards.length) * 100;

    return (
        <div className="mx-auto max-w-4xl space-y-8 pt-6 px-4 pb-12">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" onClick={() => router.push(`/study/${contentId}`)}>
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Flashcards Review</h1>
                        <p className="text-sm text-muted-foreground mt-1">
                            Card {currentIndex + 1} of {flashcards.length}
                        </p>
                    </div>
                </div>
                <Button variant="outline" size="sm" onClick={handleGenerate} disabled={isGenerating}>
                    <RotateCcw className="h-4 w-4 mr-2" />
                    {isGenerating ? "Regenerating..." : "Regenerate"}
                </Button>
            </div>

            <Progress value={progress} className="h-2" />

            <div
                className="flex flex-col items-center justify-center pt-8 md:pt-12"
                {...gestures}
                onKeyDown={event => {
                    if (event.altKey || event.ctrlKey || event.metaKey) return;
                    if (event.key === "ArrowRight") handleNext();
                    if (event.key === "ArrowLeft") handlePrev();
                }}
            >
                <FlipCard
                    key={flashcards[currentIndex].id}
                    flashcard={flashcards[currentIndex]}
                    isFlipped={isFlipped}
                    onFlip={() => setIsFlipped(!isFlipped)}
                />

                <div className="mt-12 w-full flex items-center justify-between md:justify-center md:gap-8 gap-4 px-4 sm:px-0">
                    <Button
                        variant="outline"
                        size="lg"
                        onClick={handlePrev}
                        disabled={currentIndex === 0}
                        className="w-[45%] md:w-40 h-14"
                        title="Arrow Left"
                    >
                        <ChevronLeft className="h-5 w-5 mr-2" />
                        Previous
                    </Button>

                    <Button
                        size="lg"
                        onClick={handleNext}
                        disabled={currentIndex === flashcards.length - 1}
                        className="w-[45%] md:w-40 h-14"
                        title="Arrow Right"
                    >
                        Next
                        <ChevronRight className="h-5 w-5 ml-2" />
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
