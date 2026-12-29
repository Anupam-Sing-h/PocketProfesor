export const materialTitles = { notes: "Structured notes" } as const;
export type MaterialKind = keyof typeof materialTitles;

export interface CitedText {
    text: string;
    sources: number[];
}

export interface StudyMaterial {
    version: string;
    kind: MaterialKind;
    data: { title: string; sections: { heading: string; points: CitedText[] }[] };
    evidence: Record<string, string>;
    coverage: { sampled: number; total: number; shortened: number };
}
