import { toast } from "sonner";
import type {
    Content,
    ContentPassage,
    ContentSummary,
    FlashcardSet,
    Quiz,
    QuizEvaluation,
    ReviewQueue,
    ReviewReceipt,
    ReviewRequest,
    ChatMessage,
    StudyOverview,
} from "@/types";
import { accessTokenExpiresAt, clearExpiredSession, clearSession, getAccessToken, localSessionOwner, signInRequired } from "@/lib/session";
import { isPdfUploadId, pdfUploadFingerprint, readPdfUploads, savePdfUpload } from "@/lib/pdf-uploads";
import { pdfBytes, pdfMiB } from "@/lib/profile";
import type { MaterialKind, SchedulePreferences, StudyMaterial } from "@/lib/study-material";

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
    constructor(readonly status: number, message: string, readonly code?: string) { super(message); }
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
        clearSession(token, accessTokenExpiresAt(token) <= Date.now() ? "expired" : "ended");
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
        let detail = typeof error?.detail === "string" ? error.detail : `HTTP ${response.status}`;
        if (response.status === 429) {
            if (response.headers.has("X-Usage-Reset")) {
                detail = "Daily study limit reached. New requests can start after midnight UTC.";
            } else {
                const seconds = Number(retryAfter);
                detail = retryAfter && /^[0-9]+$/.test(retryAfter) && Number.isSafeInteger(seconds) && seconds > 0
                    ? `Study requests are limited right now. Try again in ${seconds} ${seconds === 1 ? "second" : "seconds"}.`
                    : "Study requests are limited right now. Try again shortly.";
            }
        }
        throw new ApiError(response.status, detail, typeof error?.error_code === "string" ? error.error_code : undefined);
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

type PdfResult = { content_id: string; title: string; status: string };
type PdfAction = "match" | "copy" | { contentId: string };
export type LibraryCursor = Pick<ContentSummary, "id" | "created_at">;
export type LibraryPage = { contents: ContentSummary[]; next_cursor: LibraryCursor | null };

class ApiClient {
    private readonly pendingPdfUploads = new Map<string, Promise<PdfResult>>();

    private async request<T>(
        endpoint: string,
        options: RequestInit = {}
    ): Promise<T> {
        const { response, checkSession } = await sessionFetch(endpoint, options);
        const data = await response.json();
        checkSession();
        return data;
    }

    getReviewQueue(contentId?: string, signal?: AbortSignal) {
        const query = contentId ? `?content_id=${encodeURIComponent(contentId)}` : "";
        return this.request<ReviewQueue>(`/review-queue${query}`, { signal });
    }

    getReviewHistory() {
        return this.request<unknown>("/review-history");
    }

    rateFlashcard(payload: ReviewRequest) {
        return this.request<ReviewReceipt>("/flashcard-review-events", {
            method: "POST", body: JSON.stringify(payload),
        });
    }

    addQuizReviewCard(contentId: string, versionId: string, questionId: number) {
        return this.request<{ status: "added" | "already_added" }>("/quiz/review-card", {
            method: "POST",
            body: JSON.stringify({ content_id: contentId, version_id: versionId, question_id: questionId }),
        });
    }

    // ─── Content ───

    async processVideo(url: string) {
        return this.request<{ content_id: string; title: string; status: string }>(
            "/process-video",
            { method: "POST", body: JSON.stringify({ url }), headers: { "Idempotency-Key": crypto.randomUUID() } }
        );
    }

    processPdf(file: File) {
        return this.uploadPdf(file, "match");
    }

    processPdfCopy(file: File) {
        return this.uploadPdf(file, "copy");
    }

    resumePdf(contentId: string, file: File) {
        return this.uploadPdf(file, { contentId });
    }

    canResumePdf(contentId: string) {
        const token = getAccessToken();
        const owner = token && localSessionOwner(token);
        try {
            return Boolean(owner && readPdfUploads(owner).some(upload => upload.contentId === contentId && !upload.unavailable));
        } catch {
            return false;
        }
    }

    async hasPdfUpload(file: File) {
        const token = getAccessToken();
        const owner = token && localSessionOwner(token);
        if (!owner || file.size > pdfBytes) return false;
        const fingerprint = await pdfUploadFingerprint(file);
        if (getAccessToken() !== token) return false;
        const latest = readPdfUploads(owner).findLast(upload => upload.fingerprint === fingerprint);
        return Boolean(latest?.contentId || latest?.unavailable);
    }

    private async uploadPdf(file: File, action: PdfAction) {
        const token = getAccessToken();
        const owner = token && localSessionOwner(token);
        if (!owner) {
            clearExpiredSession();
            throw new ApiError(401, signInRequired);
        }
        if (file.size > pdfBytes) throw new Error(`Maximum file size is ${pdfMiB} MiB.`);
        const fingerprint = await pdfUploadFingerprint(file);
        if (getAccessToken() !== token) throw new ApiError(401, signInRequired);

        const uploads = readPdfUploads(owner);
        const previous = uploads.findLast(entry => entry.fingerprint === fingerprint);
        const target = typeof action === "object" ? uploads.find(entry => entry.contentId === action.contentId) : undefined;
        if (typeof action === "object" && target?.fingerprint !== fingerprint) {
            throw new Error("Select the original PDF with the same filename to resume this upload.");
        }
        if (action === "copy" && !previous?.contentId && !previous?.unavailable) {
            throw new Error("Confirm the current upload before starting a new copy.");
        }
        const existing = target ?? (action === "match" ? previous : undefined);
        if (existing?.unavailable) {
            throw new ApiError(404, "This PDF import is no longer available.", "pdf_import_unavailable");
        }
        const upload = existing ?? { fingerprint, requestId: crypto.randomUUID() };
        const pending = this.pendingPdfUploads.get(upload.requestId);
        if (pending) return pending;
        if (!existing) savePdfUpload(owner, upload);

        const formData = new FormData();
        formData.append("file", file);
        const send = async () => {
            if (getAccessToken() !== token) throw new ApiError(401, signInRequired);
            return this.request<PdfResult>("/process-pdf", {
                method: "POST",
                body: formData,
                headers: { "Idempotency-Key": upload.requestId },
            });
        };
        const locks = globalThis.navigator?.locks;
        const request = locks
            ? Promise.resolve(locks.request(`pocketprofessor.pdfUpload.${upload.requestId}`, { ifAvailable: true }, lock => {
                if (!lock) throw new ApiError(409, "This PDF upload is already being sent in another tab.");
                return send();
            }))
            : send();
        const transfer = request.then(result => {
            if (getAccessToken() !== token) throw new ApiError(401, signInRequired);
            if (!isPdfUploadId(result.content_id) || (upload.contentId && upload.contentId !== result.content_id)) {
                throw new Error("The server returned a different PDF lesson.");
            }
            savePdfUpload(owner, { ...upload, contentId: result.content_id });
            return result;
        }).catch(error => {
            if (getAccessToken() === token && error instanceof ApiError &&
                error.status === 404 && error.code === "pdf_import_unavailable") {
                savePdfUpload(owner, { ...upload, unavailable: true });
            }
            throw error;
        }).finally(() => {
            this.pendingPdfUploads.delete(upload.requestId);
        });
        this.pendingPdfUploads.set(upload.requestId, transfer);
        return transfer;
    }

    async getContents(signal?: AbortSignal) {
        return this.request<{ contents: Content[] }>("/contents", { signal });
    }

    async getContentSummaries({ limit, signal }: { limit?: number; signal?: AbortSignal } = {}) {
        const query = limit === undefined ? "" : `?${new URLSearchParams({ limit: String(limit) })}`;
        return this.request<{ contents: ContentSummary[] }>(`/content-summaries${query}`, { signal });
    }

    getLibraryPage({ search, sourceType, cursor, signal }: {
        search: string; sourceType?: "pdf" | "youtube"; cursor: LibraryCursor | null; signal: AbortSignal;
    }) {
        const query = new URLSearchParams({ limit: "24" });
        if (search) query.set("q", search);
        if (sourceType) query.set("source_type", sourceType);
        if (cursor) {
            query.set("before_created_at", cursor.created_at);
            query.set("before_id", cursor.id);
        }
        return this.request<LibraryPage>(`/content-summaries/page?${query}`, { signal });
    }

    async getContent(id: string, signal?: AbortSignal) {
        return this.request<Content>(`/contents/${id}`, { signal });
    }

    async getStudyOverview(id: string, signal?: AbortSignal) {
        return this.request<StudyOverview>(`/study-overview/${encodeURIComponent(id)}`, { signal });
    }

    async getContentPreview(id: string) {
        return this.request<{ text: string }>(`/contents/${encodeURIComponent(id)}/preview`);
    }

    async getContentPassage(id: string, index: number, signal: AbortSignal, sourceId?: string) {
        const query = sourceId ? `?${new URLSearchParams({ source_id: sourceId })}` : "";
        return this.request<ContentPassage>(`/contents/${encodeURIComponent(id)}/passages/${index}${query}`, { signal });
    }

    getStudyMaterial(id: string, kind: MaterialKind, signal: AbortSignal) {
        return this.request<StudyMaterial>(`/study-material/${encodeURIComponent(id)}/${kind}`, { signal });
    }

    generateStudyMaterial(id: string, kind: MaterialKind, requestId: string, preferences?: SchedulePreferences) {
        return this.request<StudyMaterial>("/generate-study-material", { method: "POST",
            body: JSON.stringify({ content_id: id, kind, request_id: requestId, preferences }) });
    }

    async getContentSummary(id: string) {
        return this.request<ContentSummary>(`/contents/${encodeURIComponent(id)}/summary`);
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
