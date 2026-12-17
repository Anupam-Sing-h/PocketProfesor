import {
    capacityResponse,
    errorResponse,
    exceedsCharacters,
    jsonResponse,
    postJson,
    proxyError,
    readJson,
    RequestError,
} from '@/lib/api-proxy';
import { fetchTranscript } from '@/lib/youtube-transcript';

const MAX_ACTIVE_TRANSCRIPT_REQUESTS = 4;
let activeTranscriptRequests = 0;

function extractVideoId(url: string): string | null {
    const patterns = [
        /(?:v=|v\/|vi\/|youtu\.be\/|embed\/|shorts\/)([a-zA-Z0-9_-]{11})/,
        /(?:https?:\/\/)?(?:www\.)?youtube\.com\/watch\?v=([a-zA-Z0-9_-]{11})/,
        /(?:https?:\/\/)?youtu\.be\/([a-zA-Z0-9_-]{11})/,
    ];
    for (const pattern of patterns) {
        const match = url.match(pattern);
        if (match) return match[1];
    }
    return null;
}

export async function POST(request: Request) {
    if (process.env.SEEDED_DEMO === '1') {
        return errorResponse('The seeded demo is read-only.', 405);
    }

    const fallback = 'Failed to process video';
    try {
        const { url } = await readJson(request);

        if (typeof url !== 'string' || !url) {
            throw new RequestError('URL is required', 400);
        }

        const videoId = extractVideoId(url);
        if (!videoId) {
            throw new RequestError('Invalid YouTube URL', 400);
        }

        if (activeTranscriptRequests >= MAX_ACTIVE_TRANSCRIPT_REQUESTS) return capacityResponse();
        activeTranscriptRequests += 1;
        let result;
        try {
            const signal = AbortSignal.any([request.signal, AbortSignal.timeout(30_000)]);
            result = await fetchTranscript(videoId, 'en', signal);
        } catch {
            request.signal.throwIfAborted();
            console.warn('Transcript fetch failed in the proxy. Trying the backend.');
        } finally {
            activeTranscriptRequests -= 1;
        }

        if (!result) {
            return await jsonResponse(await postJson('/process-video', { url }), fallback);
        }
        const { transcriptText, title, duration, languageCode } = result;
        if (!transcriptText) throw new RequestError('No transcript available for this video', 400);
        if (exceedsCharacters(transcriptText, 200000)) {
            throw new RequestError('Transcripts must be 200,000 characters or fewer.', 413, 'transcript_too_large');
        }

        const response = await postJson('/process-video-with-transcript', {
            url,
            title,
            transcript_text: transcriptText,
            thumbnail_url: `https://img.youtube.com/vi/${videoId}/maxresdefault.jpg`,
            duration,
            language_code: languageCode,
        });
        return await jsonResponse(response, fallback);
    } catch (error) {
        return proxyError(error, fallback);
    }
}
