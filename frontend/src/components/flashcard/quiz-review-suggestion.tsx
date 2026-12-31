"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";

export function QuizReviewSuggestion({ contentId, versionId, questionId }: {
    contentId: string;
    versionId: string;
    questionId: number;
}) {
    const saving = useRef(false);
    const [status, setStatus] = useState<"idle" | "saving" | "added" | "already_added" | "failed">("idle");
    const saved = status === "added" || status === "already_added";

    async function add() {
        if (saving.current || saved) return;
        saving.current = true;
        setStatus("saving");
        try {
            const result = await api.addQuizReviewCard(contentId, versionId, questionId);
            setStatus(result.status);
        } catch {
            setStatus("failed");
        } finally {
            saving.current = false;
        }
    }

    return (
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
            <Button size="sm" variant="outline" className="min-h-11 aria-disabled:opacity-70"
                aria-disabled={saved || status === "saving"} onClick={() => void add()}>
                {status === "saving" ? "Adding…" : status === "failed" ? "Retry adding card" :
                    status === "added" ? "Added" : status === "already_added" ? "Already in deck" : "Add to review"}
            </Button>
            <Button asChild variant="link" className="min-h-11 px-1">
                <Link href={saved ? `/review/${contentId}` : `/study/${contentId}#lesson-source`}>
                    {saved ? "Open review queue" : "Open source lesson"}
                </Link>
            </Button>
            {saved && <p role="status" className="w-full text-sm text-muted-foreground">
                {status === "added" ? "Added to this lesson’s flashcards." : "This question is already in the flashcard deck."}
            </p>}
            {status === "failed" && <p role="alert" className="w-full text-sm">Could not confirm that the card was added.</p>}
        </div>
    );
}
