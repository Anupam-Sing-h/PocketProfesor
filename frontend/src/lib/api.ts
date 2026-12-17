import type {
    Content,
    FlashcardSet,
    Quiz,
    QuizEvaluation,
    ChatMessage,
} from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function fetchWithRetry(url: string, options: RequestInit, retries = 2): Promise<Response> {
    // Only idempotent GETs are retried. Retrying POSTs (e.g. generate-flashcards)
    // would re-run expensive, non-idempotent AI work on the backend.
    const method = (options.method ?? "GET").toUpperCase();
    if (method !== "GET" || options.signal) retries = 0;

    for (let i = 0; i <= retries; i++) {
        try {
            const response = await fetch(url, options);
            if (response.ok) return response;
            if (response.status >= 500 && i < retries) {
                await new Promise(r => setTimeout(r, 1000 * (i + 1)));
                continue;
            }
            return response;
        } catch (error) {
            if (i === retries) throw error;
            await new Promise(r => setTimeout(r, 1000 * (i + 1)));
        }
    }
    throw new Error("Request failed after retries");
}

export class ApiError extends Error {
    constructor(readonly status: number, message: string) { super(message); }
}

class ApiClient {
    private async request<T>(
        endpoint: string,
        options?: RequestInit
    ): Promise<T> {
        const response = await fetchWithRetry(`${API_BASE}${endpoint}`, {
            headers: { "Content-Type": "application/json", ...options?.headers },
            ...options,
        });

        if (!response.ok) {
            const error = await response
                .json()
                .catch(() => ({ detail: "Network error" }));
            throw new ApiError(response.status, error.detail || `HTTP ${response.status}`);
        }

        return response.json();
    }

    // ─── Content ───

    async processVideo(url: string) {
        return this.request<{ content_id: string; title: string; status: string }>(
            "/process-video",
            { method: "POST", body: JSON.stringify({ url }) }
        );
    }

    async processPdf(file: File) {
        const formData = new FormData();
        formData.append("file", file);
        const response = await fetch(`${API_BASE}/process-pdf`, {
            method: "POST",
            body: formData,
        });
        if (!response.ok) {
            const error = await response
                .json()
                .catch(() => ({ detail: "Upload failed" }));
            throw new Error(error.detail || `HTTP ${response.status}`);
        }
        return response.json() as Promise<{
            content_id: string;
            title: string;
            status: string;
        }>;
    }

    async getContents(signal?: AbortSignal) {
        return this.request<{ contents: Content[] }>("/contents", { signal });
    }

    async getContent(id: string, signal?: AbortSignal) {
        return this.request<Content>(`/contents/${id}`, { signal });
    }

    async deleteContent(id: string) {
        return this.request<{ status: string }>(`/contents/${id}`, {
            method: "DELETE",
        });
    }

    // ─── Flashcards ───

    async generateFlashcards(contentId: string, requestId: string = crypto.randomUUID()) {
        return this.request<FlashcardSet>("/generate-flashcards", {
            method: "POST",
            body: JSON.stringify({ content_id: contentId, request_id: requestId }),
        });
    }

    async getFlashcards(contentId: string) {
        return this.request<FlashcardSet>(`/flashcards/${contentId}`);
    }

    // ─── Quiz ───

    async generateQuiz(contentId: string, requestId: string = crypto.randomUUID()) {
        return this.request<Quiz>("/generate-quiz", {
            method: "POST",
            body: JSON.stringify({ content_id: contentId, request_id: requestId }),
        });
    }

    async getQuiz(contentId: string) {
        return this.request<Quiz>(`/quiz/${contentId}`);
    }

    async evaluateQuiz(contentId: string, answers: Record<number, string>, versionId: string, requestId: string) {
        return this.request<QuizEvaluation>("/quiz/evaluate", {
            method: "POST",
            body: JSON.stringify({ content_id: contentId, answers, version_id: versionId, request_id: requestId }),
        });
    }

    // ─── Chat (SSE streaming) ───

    async *chat(
        contentId: string,
        message: string,
        sessionId: string,
        requestId: string
    ): AsyncGenerator<
        | { type: "chunk"; content: string }
        | { type: "sources"; sources: ChatMessage["sources"] }
    > {
        const response = await fetch(`${API_BASE}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                content_id: contentId,
                message,
                session_id: sessionId,
                request_id: requestId,
            }),
        });

        if (!response.ok) {
            const error = await response
                .json()
                .catch(() => ({ detail: "Chat failed" }));
            throw new Error(error.detail || `HTTP ${response.status}`);
        }

        const reader = response.body?.getReader();
        if (!reader) throw new Error("No response body");

        const decoder = new TextDecoder("utf-8", { fatal: true });
        let buffer = "";
        let receivedText = false;
        try {
            while (true) {
                const { done, value } = await reader.read();
                if (done) throw new Error("The connection was interrupted.");

                buffer += decoder.decode(value, { stream: true });
                const frames = buffer.split(/\r?\n\r?\n/);
                buffer = frames.pop() ?? "";
                for (const frame of frames) {
                    if (frame.startsWith(":")) continue;
                    if (!frame.startsWith("data:")) throw new Error("Invalid chat event.");
                    const event = JSON.parse(frame.slice(5));
                    if (event.type === "done" && receivedText) return;
                    if (event.type === "error") throw new Error(event.message);
                    if (event.type === "chunk" && typeof event.content === "string") {
                        receivedText ||= Boolean(event.content.trim());
                        yield { type: "chunk", content: event.content };
                    } else if (event.type === "sources" && Array.isArray(event.sources)) {
                        yield { type: "sources", sources: event.sources };
                    } else {
                        throw new Error("Invalid chat event.");
                    }
                }
            }
        } finally {
            await reader.cancel().catch(() => {});
        }
    }

    async getChatHistory(contentId: string) {
        return this.request<{ messages: ChatMessage[] }>(
            `/chat/history/${contentId}`
        );
    }

    async clearChatHistory(sessionId: string) {
        return this.request<{ status: string }>(`/chat/history/${sessionId}`, {
            method: "DELETE",
        });
    }

    // ─── Study Progress ───

    async getStudyProgress(contentId: string) {
        return this.request<{ content_id: string; flashcards_reviewed: number; quiz_score: number; quiz_attempts: number; }>(`/study-progress/${contentId}`);
    }

    async updateFlashcardProgress(contentId: string) {
        return this.request<{ status: string, flashcards_reviewed: number }>(`/study-progress/${contentId}/flashcard-reviewed`, {
            method: "POST"
        });
    }
}

export const api = new ApiClient();
