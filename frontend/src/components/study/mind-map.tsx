import { MaterialCitations } from "@/components/study/material-citations";
import type { MindMap } from "@/lib/study-material";

export function MindMapView({ map, evidence, contentId }: {
    map: MindMap;
    evidence: Record<string, string>;
    contentId: string;
}) {
    return (
        <section aria-label="Mind map topics" className="space-y-2 [overflow-wrap:anywhere]">
            <div className="rounded-xl border border-primary/40 bg-primary/10 p-4">
                <h3 className="font-semibold">Main topic</h3>
                <p>{map.root.text}</p>
                <MaterialCitations sources={map.root.sources} evidence={evidence} contentId={contentId} />
            </div>
            <ul className="ml-3 space-y-3 border-l-2 border-primary/40 pl-4 sm:ml-6 sm:pl-6">
                {map.branches.map(branch => <li key={branch.label} className="relative rounded-lg border bg-card p-3
                    before:absolute before:-left-[1.125rem] before:top-6 before:w-4 before:border-t-2 before:border-primary/40
                    sm:before:-left-[1.625rem] sm:before:w-6">
                    <details open>
                        <summary className="min-h-11 cursor-pointer py-2 font-semibold focus-visible:outline-2 focus-visible:outline-ring">
                            {branch.label}
                        </summary>
                        <p>{branch.explanation.text}</p>
                        <MaterialCitations sources={branch.explanation.sources} evidence={evidence} contentId={contentId} />
                        {branch.children.length > 0 && <ul className="space-y-2 border-l-2 pl-3">
                            {branch.children.map(topic => <li key={topic.label} className="rounded-md bg-muted p-3">
                                <h4 className="font-medium">{topic.label}</h4>
                                <p>{topic.explanation.text}</p>
                                <MaterialCitations sources={topic.explanation.sources} evidence={evidence} contentId={contentId} />
                            </li>)}
                        </ul>}
                    </details>
                </li>)}
            </ul>
        </section>
    );
}
