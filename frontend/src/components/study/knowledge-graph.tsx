"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { MaterialCitations } from "@/components/study/material-citations";
import type { KnowledgeGraph } from "@/lib/study-material";

const width = 720;
const height = 390;

function conceptPositions(graph: KnowledgeGraph) {
    return graph.concepts.map((concept, index) => {
        const angle = Math.PI * 2 * index / graph.concepts.length;
        return { ...concept, x: width / 2 + 244 * Math.cos(angle), y: height / 2 + 145 * Math.sin(angle) };
    });
}

function GraphDiagram({ graph, selected, onSelect }: { graph: KnowledgeGraph; selected: string; onSelect: (id: string) => void }) {
    const canvas = useRef<HTMLCanvasElement>(null);
    const positions = conceptPositions(graph);

    useEffect(() => {
        const context = canvas.current?.getContext("2d");
        if (!context) return;
        context.clearRect(0, 0, width, height);
        const points = new Map(conceptPositions(graph).map(point => [point.id, point]));
        for (const edge of graph.relationships) {
            const from = points.get(edge.source);
            const to = points.get(edge.target);
            if (!from || !to) continue;
            const connected = !selected || edge.source === selected || edge.target === selected;
            const angle = Math.atan2(to.y - from.y, to.x - from.x);
            const arrowX = from.x + 0.68 * (to.x - from.x);
            const arrowY = from.y + 0.68 * (to.y - from.y);
            context.strokeStyle = connected ? "#7c70c9" : "#9b9ba7";
            context.lineWidth = connected ? 3 : 1;
            context.beginPath();
            context.moveTo(from.x, from.y);
            context.lineTo(to.x, to.y);
            context.moveTo(arrowX - 13 * Math.cos(angle - 0.55), arrowY - 13 * Math.sin(angle - 0.55));
            context.lineTo(arrowX, arrowY);
            context.lineTo(arrowX - 13 * Math.cos(angle + 0.55), arrowY - 13 * Math.sin(angle + 0.55));
            context.stroke();
        }
    }, [graph, selected]);

    return <div className="relative hidden aspect-[720/390] rounded-xl border bg-muted/30 md:block">
        <canvas ref={canvas} width={width} height={height} aria-hidden="true" className="h-full w-full" />
        {positions.map(concept => <Button key={concept.id} variant={selected === concept.id ? "default" : "outline"}
            title={concept.label} aria-pressed={selected === concept.id} onClick={() => onSelect(concept.id === selected ? "" : concept.id)}
            className="absolute min-h-11 max-w-36 -translate-x-1/2 -translate-y-1/2 overflow-hidden bg-card aria-pressed:bg-primary aria-pressed:text-primary-foreground"
            style={{ left: `${concept.x / width * 100}%`, top: `${concept.y / height * 100}%` }}>
            <span className="truncate">{concept.label}</span>
        </Button>)}
    </div>;
}

export function KnowledgeGraphView({ graph, evidence, contentId }: {
    graph: KnowledgeGraph;
    evidence: Record<string, string>;
    contentId: string;
}) {
    const [selected, setSelected] = useState("");
    const labels = new Map(graph.concepts.map(concept => [concept.id, concept.label]));
    const concepts = graph.concepts.filter(concept => !selected || concept.id === selected);
    const edges = graph.relationships.filter(edge => !selected || edge.source === selected || edge.target === selected);

    return <section aria-label="Knowledge graph" className="space-y-4 [overflow-wrap:anywhere]">
        <label className="flex flex-wrap items-center gap-3 font-medium">Filter relationships by concept
            <select value={selected} onChange={event => setSelected(event.target.value)}
                className="min-h-11 max-w-full rounded-md border border-input bg-background px-3 focus-visible:outline-2 focus-visible:outline-ring">
                <option value="">All concepts</option>
                {graph.concepts.map(concept => <option value={concept.id} key={concept.id}>{concept.label}</option>)}
            </select>
        </label>
        <GraphDiagram graph={graph} selected={selected} onSelect={setSelected} />
        <section aria-label="Source-backed relationships">
            <h3 className="text-lg font-semibold">Relationships</h3>
            <p className="text-sm text-muted-foreground" role="status">{edges.length} {edges.length === 1 ? "relationship" : "relationships"}</p>
            <ol className="mt-2 space-y-3">
                {edges.map(edge => <li key={JSON.stringify([edge.source, edge.target, edge.label])} className="space-y-2 rounded-lg border bg-card p-3">
                    <p className="flex flex-wrap items-center gap-2">
                        <strong className="rounded-md bg-primary/10 px-2 py-1">{labels.get(edge.source)}</strong>
                        <span>{edge.label} <span aria-hidden>→</span></span>
                        <strong className="rounded-md bg-primary/10 px-2 py-1">{labels.get(edge.target)}</strong>
                    </p>
                    <p>{edge.evidence.text}</p>
                    <MaterialCitations sources={edge.evidence.sources} evidence={evidence} contentId={contentId} />
                </li>)}
            </ol>
        </section>
        <section aria-label="Concept definitions">
            <h3 className="text-lg font-semibold">Concepts</h3>
            <dl className="mt-2 space-y-3">
                {concepts.map(concept => <div key={concept.id} className="rounded-lg border bg-card p-3">
                    <dt className="font-medium">{concept.label}</dt>
                    <dd><p>{concept.explanation.text}</p>
                        <MaterialCitations sources={concept.explanation.sources} evidence={evidence} contentId={contentId} />
                    </dd>
                </div>)}
            </dl>
        </section>
    </section>;
}
