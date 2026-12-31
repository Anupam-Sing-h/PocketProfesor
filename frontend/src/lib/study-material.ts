export const materialTitles = {
    notes: "Structured notes", schedule: "Study schedule", "mind-map": "Mind map", "knowledge-graph": "Knowledge graph",
} as const;
export type MaterialKind = keyof typeof materialTitles;

export interface CitedText {
    text: string;
    sources: number[];
}

export interface SchedulePreferences {
    goal: string;
    start_date: string;
    weekdays: number[];
    minutes: number;
    session_count: number;
}

export interface MindMapTopic {
    label: string;
    explanation: CitedText;
}

export interface MindMap {
    title: string;
    root: CitedText;
    branches: (MindMapTopic & { children: MindMapTopic[] })[];
}

export interface KnowledgeGraph {
    title: string;
    concepts: (MindMapTopic & { id: string })[];
    relationships: { source: string; target: string; label: string; evidence: CitedText }[];
}

interface MaterialVersion {
    version: string;
    evidence: Record<string, string>;
    coverage: { sampled: number; total: number; shortened: number };
}

export type StudyMaterial = MaterialVersion & (
    | { kind: "notes"; data: { title: string; sections: { heading: string; points: CitedText[] }[] } }
    | { kind: "schedule"; data: { title: string; preferences: SchedulePreferences;
        sessions: { title: string; date: string; minutes: number; task: CitedText }[] } }
    | { kind: "mind-map"; data: MindMap }
    | { kind: "knowledge-graph"; data: KnowledgeGraph }
);
