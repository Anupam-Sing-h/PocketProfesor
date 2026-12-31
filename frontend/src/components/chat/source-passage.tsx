"use client";

import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { ContentPassage } from "@/types";

export function SourcePassage({ contentId, index, sourceNumber, sourceId }: {
    contentId: string;
    index: number;
    sourceNumber: number;
    sourceId?: string;
}) {
    const id = useId();
    const [open, setOpen] = useState(false);
    const [attempt, setAttempt] = useState(0);
    const [passage, setPassage] = useState<ContentPassage | null>(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        if (!open) return;
        const request = new AbortController();
        api.getContentPassage(contentId, index, request.signal, sourceId).then((result) => {
            if (!request.signal.aborted) setPassage(result);
        }).catch(() => {
            if (!request.signal.aborted) setFailed(true);
        });
        return () => request.abort();
    }, [open, contentId, index, sourceId, attempt]);

    return (
        <>
            <Button type="button" variant="link" className="min-h-11 px-1" aria-expanded={open} aria-controls={id}
                onClick={() => {
                    setPassage(null);
                    setFailed(false);
                    setOpen(!open);
                }}>
                {open ? `Close source passage ${sourceNumber}` : `Read source passage ${sourceNumber}`}
            </Button>
            <div id={id} hidden={!open} className="border-l-2 border-border pl-3 text-foreground">
                {open && !passage && !failed && <p role="status">Loading source passage…</p>}
                {failed && (
                    <>
                        <p role="alert">Source passage unavailable.</p>
                        <Button type="button" variant="link" className="min-h-11 px-1" onClick={() => {
                            setFailed(false);
                            setAttempt(attempt + 1);
                        }}>Retry source passage {sourceNumber}</Button>
                    </>
                )}
                {passage && (
                    <>
                        {passage.page !== null && <p className="font-medium">Page {passage.page}</p>}
                        <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{passage.text}</p>
                    </>
                )}
            </div>
        </>
    );
}
