// ─── Content ───
export interface ContentSummary {
    id: string;
    title: string;
    source_type: "youtube" | "pdf";
    status: "processing" | "ready" | "error";
    created_at: string;
    thumbnail_url?: string | null;
    page_count?: number | null;
    duration?: string | null;
}

export interface Content extends ContentSummary {
    source_url: string | null;
    raw_text: string;
}

// ─── Flashcard ───
export interface Flashcard {
    id: number;
    stable_card_id: number;
    content_id: string;
    front: string;
    back: string;
    difficulty: "easy" | "medium" | "hard";
    order_index: number;
}

export interface FlashcardSet {
    version_id: string;
    flashcards: Flashcard[];
    content_id: string;
}

export type ReviewRating = "again" | "hard" | "good" | "easy";

export interface ReviewRequest {
    content_id: string;
    stable_card_id: number;
    version_id: string;
    request_id: string;
    rating: ReviewRating;
}

export interface ReviewReceipt extends ReviewRequest {
    reviewed_at: string;
    due_at: string;
    scheduler_version: string;
}

export interface QueuedFlashcard extends Flashcard {
    version_id: string;
    lesson_title: string;
    due_at: string | null;
}

export interface ReviewQueue {
    cards: QueuedFlashcard[];
    due_count: number;
    checked_at: string;
    next_due_at: string | null;
}

// ─── Quiz ───
export interface QuizQuestion {
    id: number;
    question: string;
    options: string[];
}

export interface Quiz {
    version_id: string;
    latest_result: Pick<QuizEvaluation, "score" | "total" | "percentage"> | null;
    questions: QuizQuestion[];
    content_id: string;
}

export interface QuizResult {
    question_id: number;
    correct: boolean;
    selected_answer: string;
    correct_answer: string;
    explanation: string;
}

export interface QuizEvaluation {
    score: number;
    total: number;
    percentage: number;
    results: QuizResult[];
}

// ─── Chat ───
export interface ContentPassage {
    text: string;
    page: number | null;
}

export interface ChatMessage {
    id: string;
    role: "user" | "assistant";
    message: string;
    sources?: (string | { text_preview?: string; [key: string]: unknown })[];
    created_at: string;
    session_id?: string;
}

// ─── Study Progress ───
export interface StudyProgress {
    content_id: string;
    flashcards_reviewed: number;
    quiz_score: number;
    quiz_attempts: number;
    last_studied: string;
}

export interface StudyOverview {
    content: ContentSummary;
    flashcard_count: number;
    quiz_count: number;
    chat_count: number;
    progress: Omit<StudyProgress, "last_studied">;
}

// ─── API Response ───
export interface ApiResponse<T> {
    data: T;
    error?: string;
}
