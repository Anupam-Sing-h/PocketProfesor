import { toast } from "sonner";
import type {
    Content,
    FlashcardSet,
    Quiz,
    QuizEvaluation,
    ChatMessage,
} from "@/types";
import { clearExpiredSession, clearSession, getAccessToken, signInRequired } from "@/lib/session";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function fetchWithRetry(send: () => Promise<Response>, options: RequestInit, retries = 2): Promise<Response> {
    // Only idempotent GETs are retried. Retrying POSTs (e.g. generate-flashcards)
    // would re-run expensive, non-idempotent AI work on the backend.
    const method = (options.method ?? "GET").toUpperCase();
    if (method !== "GET" || options.signal) retries = 0;

    for (let i = 0; i <= retries; i++) {
        try {
            const response = await send();
            if (response.ok) return response;
            if (response.status >= 500 && i < retries) {
                void response.body?.cancel().catch(() => undefined);
                await new Promise(r => setTimeout(r, 1000 * (i + 1)));
                continue;
            }
            return response;
        } catch (error) {
            if (i === retries || error instanceof ApiError) throw error;
            await new Promise(r => setTimeout(r, 1000 * (i + 1)));
        }
    }
    throw new Error("Request failed after retries");
}

export class ApiError extends Error {
    constructor(readonly status: number, message: string) { super(message); }
}

async function sessionFetch(endpoint: string, options: RequestInit) {
    const token = getAccessToken();
    if (!token) {
        clearExpiredSession();
        throw new ApiError(401, signInRequired);
    }

    const headers = new Headers(options.headers);
    if (typeof options.body === "string") headers.set("Content-Type", "application/json");
    headers.set("Authorization", `Bearer ${token}`);
    function checkSession() {
        if (getAccessToken() === token) return;
        clearExpiredSession();
        throw new ApiError(401, signInRequired);
    }

    const response = await fetchWithRetry(() => {
        checkSession();
        return fetch(`${API_BASE}${endpoint}`, { ...options, headers, cache: "no-store", redirect: "error" });
    }, options);

    if (response.status === 401) {
        clearSession(token);
        void response.body?.cancel().catch(() => undefined);
        throw new ApiError(401, signInRequired);
    }
    try {
        checkSession();
    } catch (error) {
        void response.body?.cancel().catch(() => undefined);
        throw error;
    }
    if (!response.ok) {
        const error = await response.json().catch(() => null);
        checkSession();
        const retryAfter = response.headers.get("Retry-After");
        const retryMessage = retryAfter && /^[0-9]+$/.test(retryAfter) && Number(retryAfter) > 0
            ? ` Please try again in ${retryAfter} seconds.`
            : " Please try again later.";
        let detail = typeof error?.detail === "string" ? error.detail : `HTTP ${response.status}`;
        if (response.status === 429) {
            detail = response.headers.has("X-Usage-Reset")
                ? "The daily study limit has been reached. Please try again after midnight UTC."
                : `Usage limit reached.${retryMessage}`;
        }
        throw new ApiError(response.status, detail);
    }
    const warning = response.headers.get("X-Usage-Warning");
    if (warning === "50" || warning === "75" || warning === "90") {
        toast.warning(`Daily study usage has reached ${warning}% of a limit.`, {
            id: "study-usage",
            description: "Daily limits reset at midnight UTC.",
        });
    }
    return { response, checkSession };
}

class ApiClient {
    private async request<T>(
        endpoint: string,
        options: RequestInit = {}
    ): Promise<T> {
        const { response, checkSession } = await sessionFetch(endpoint, options);
        const data = await response.json();
        checkSession();
        return data;
    }

    // ─── Content ───

    async processVideo(url: string) {
        return this.request<{ content_id: string; title: string; status: string }>(
            "/process-video",
            { method: "POST", body: JSON.stringify({ url }), headers: { "Idempotency-Key": crypto.randomUUID() } }
        );
    }

    async processPdf(file: File) {
        const formData = new FormData();
        formData.append("file", file);
        return this.request<{ content_id: string; title: string; status: string }>("/process-pdf", {
            method: "POST",
            body: formData,
            headers: { "Idempotency-Key": crypto.randomUUID() },
        });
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
        const { response, checkSession } = await sessionFetch("/chat", {
            method: "POST",
            body: JSON.stringify({
                content_id: contentId,
                message,
                session_id: sessionId,
                request_id: requestId,
            }),
        });

        const reader = response.body?.getReader();
        if (!reader) throw new Error("No response body");

        const decoder = new TextDecoder("utf-8", { fatal: true });
        let buffer = "";
        let receivedText = false;
        try {
            while (true) {
                const { done, value } = await reader.read();
                checkSession();
                if (done) throw new Error("The connection was interrupted.");

                buffer += decoder.decode(value, { stream: true });
                const frames = buffer.split(/\r?\n\r?\n/);
                buffer = frames.pop() ?? "";
                for (const frame of frames) {
                    checkSession();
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
