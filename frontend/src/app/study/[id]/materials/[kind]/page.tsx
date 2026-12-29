"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { KnowledgeGraphView } from "@/components/study/knowledge-graph";
import { MaterialCitations } from "@/components/study/material-citations";
import { MindMapView } from "@/components/study/mind-map";
import { ScheduleForm } from "@/components/study/schedule-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useGeneration } from "@/hooks/use-generation";
import { ApiError, api } from "@/lib/api";
import { materialTitles, type MaterialKind, type SchedulePreferences, type StudyMaterial } from "@/lib/study-material";

export default function StudyMaterialPage() {
    const { id, kind } = useParams<{ id: string; kind: string }>();
    if (!Object.hasOwn(materialTitles, kind)) return <p>Study material not found.</p>;
    return <Material key={`${id}:${kind}`} contentId={id} kind={kind as MaterialKind} />;
}

function Material({ contentId, kind }: { contentId: string; kind: MaterialKind }) {
    const [material, setMaterial] = useState<StudyMaterial | null>(null);
    const [loading, setLoading] = useState(true);
    const [failed, setFailed] = useState(false);
    const [readAttempt, setReadAttempt] = useState(0);
    const preferences = useRef<SchedulePreferences>(undefined);
    const title = materialTitles[kind];
    const { run, pending, error, reset } = useGeneration(
        requestId => api.generateStudyMaterial(contentId, kind, requestId, preferences.current), setMaterial, true,
    );
    const label = pending ? "Generating…" : error ? "Retry generation" : material ? `Regenerate ${title.toLowerCase()}` : `Generate ${title.toLowerCase()}`;

    useEffect(() => {
        const controller = new AbortController();
        api.getStudyMaterial(contentId, kind, controller.signal).then(value => {
            if (!controller.signal.aborted) setMaterial(value);
        }).catch(cause => {
            if (!controller.signal.aborted && !(cause instanceof ApiError && cause.status === 404)) setFailed(true);
        }).finally(() => {
            if (!controller.signal.aborted) setLoading(false);
        });
        return () => controller.abort();
    }, [contentId, kind, readAttempt]);

    return (
        <div className="mx-auto max-w-3xl space-y-6 py-5">
            <Link href={`/study/${contentId}`} className="inline-flex min-h-11 items-center underline">Back to study dashboard</Link>
            <h1 className="text-3xl font-semibold">{title}</h1>
            {loading && <p role="status">Loading saved material…</p>}
            {failed && <div>
                <p role="alert">Saved material is unavailable.</p>
                <Button onClick={() => { setFailed(false); setLoading(true); setReadAttempt(readAttempt + 1); }}>Retry loading</Button>
            </div>}
            {!loading && !failed && (kind === "schedule" ? (
                <ScheduleForm pending={pending} label={label} saved={material?.kind === "schedule" ? material.data.preferences : undefined}
                    onSubmit={(event, values) => {
                        if (JSON.stringify(preferences.current) !== JSON.stringify(values)) reset();
                        preferences.current = values;
                        void run(event);
                    }} />
            ) : <Button onClick={run} aria-disabled={pending}>{label}</Button>)}
            {error && <p role="alert">{error}</p>}
            {material && <div key={material.version} className="space-y-4" aria-label="Saved study material">
                <h2 className="text-2xl font-semibold">{material.data.title}</h2>
                <p className="text-sm text-muted-foreground">
                    Based on {material.coverage.sampled} of {material.coverage.total} source passages.
                    {material.coverage.shortened > 0 && ` ${material.coverage.shortened} passages were shortened before generation.`}
                </p>
                {material.kind === "notes" && material.data.sections.map((section, i) => <Card key={i}>
                    <CardHeader><CardTitle><h3>{section.heading}</h3></CardTitle></CardHeader>
                    <CardContent><ul className="list-disc space-y-3 pl-5">
                        {section.points.map((point, j) => <li key={j}>
                            <p>{point.text}</p>
                            <MaterialCitations sources={point.sources} evidence={material.evidence} contentId={contentId} />
                        </li>)}
                    </ul></CardContent>
                </Card>)}
                {material.kind === "schedule" && <ol className="space-y-4">
                    {material.data.sessions.map(session => <li key={session.date}><Card>
                        <CardHeader>
                            <CardTitle><h3>{session.title}</h3></CardTitle>
                            <p className="text-sm text-muted-foreground"><time dateTime={session.date}>
                                {new Date(`${session.date}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "full" })}
                            </time> · {session.minutes} minutes</p>
                        </CardHeader>
                        <CardContent><p>{session.task.text}</p>
                            <MaterialCitations sources={session.task.sources} evidence={material.evidence} contentId={contentId} />
                        </CardContent>
                    </Card></li>)}
                </ol>}
                {material.kind === "mind-map" && <MindMapView map={material.data} evidence={material.evidence} contentId={contentId} />}
                {material.kind === "knowledge-graph" && <KnowledgeGraphView graph={material.data} evidence={material.evidence} contentId={contentId} />}
            </div>}
        </div>
    );
}
