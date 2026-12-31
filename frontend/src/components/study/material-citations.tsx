import { SourcePassage } from "@/components/chat/source-passage";

export function MaterialCitations({ sources, evidence, contentId }: {
    sources: number[];
    evidence: Record<string, string>;
    contentId: string;
}) {
    return Array.from(new Set(sources)).map(index => <SourcePassage key={index} contentId={contentId}
        index={index} sourceNumber={index + 1} sourceId={evidence[index]} />);
}
