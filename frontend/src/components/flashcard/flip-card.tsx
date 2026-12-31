"use client";

import { useId, type ComponentProps } from "react";
import { cn } from "@/lib/utils";
import type { Flashcard } from "@/types";

interface FlipCardProps extends ComponentProps<"button"> {
    flashcard: Flashcard;
    isFlipped: boolean;
}

export function FlipCard({ flashcard, isFlipped, className, ...buttonProps }: FlipCardProps) {
    const id = useId();
    const faceClass = "col-start-1 row-start-1 glass flex flex-col gap-5 p-4 sm:p-8 rounded-2xl border-2 group-hover:glow-border";

    return (
        <button
            {...buttonProps}
            type="button"
            className={cn("flip-card touch-pan-y w-full rounded-2xl cursor-pointer group focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring", className)}
            aria-label="Flip flashcard"
            aria-pressed={isFlipped}
            aria-describedby={isFlipped ? `${id}-answer` : `${id}-question`}
            aria-keyshortcuts="ArrowLeft ArrowRight"
        >
            <span className={cn("flip-card-inner pointer-events-none grid min-h-64 sm:min-h-80 w-full", isFlipped && "flipped")}>
                <span aria-hidden={isFlipped} className={cn("flip-card-front", faceClass)}>
                    <span className="flex justify-between gap-2 text-xs text-muted-foreground">
                        <span>Question</span>
                        <span className="capitalize">{flashcard.difficulty}</span>
                    </span>
                    <span id={`${id}-question`} className="my-auto text-xl sm:text-3xl leading-relaxed [overflow-wrap:anywhere]">
                        {flashcard.front}
                    </span>
                    <span className="text-sm text-muted-foreground">Tap or press Space to reveal</span>
                </span>
                <span aria-hidden={!isFlipped} className={cn("flip-card-back border-primary/30", faceClass)}>
                    <span className="text-left text-xs text-primary">Answer</span>
                    <span id={`${id}-answer`} className="my-auto text-xl sm:text-2xl leading-relaxed [overflow-wrap:anywhere]">
                        {flashcard.back}
                    </span>
                    <span className="text-sm text-muted-foreground">Tap or press Space for the question</span>
                </span>
            </span>
        </button>
    );
}
