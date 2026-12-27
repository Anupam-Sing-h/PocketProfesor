export type PdfUpload = { fingerprint: string; requestId: string; contentId?: string; unavailable?: true };

const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export function isPdfUploadId(value: unknown): value is string {
    return typeof value === "string" && uuid.test(value);
}

function storageKey(owner: string) {
    return `pocketprofessor.pdfUploads.${owner}`;
}

export function readPdfUploads(owner: string): PdfUpload[] {
    try {
        const value: unknown = JSON.parse(window.sessionStorage.getItem(storageKey(owner)) ?? "[]");
        if (Array.isArray(value) && value.every(item => item &&
            typeof item.fingerprint === "string" && /^[a-f0-9]{64}$/.test(item.fingerprint) &&
            isPdfUploadId(item.requestId) && (item.contentId === undefined || isPdfUploadId(item.contentId)) &&
            (item.unavailable === undefined || item.unavailable === true))) {
            return value;
        }
    } catch {
        // A failure to read saved uploads must not silently generate a new ID.
    }
    throw new Error("This tab could not read its saved PDF uploads.");
}

export function savePdfUpload(owner: string, upload: PdfUpload) {
    const uploads = readPdfUploads(owner);
    const index = uploads.findIndex(entry => entry.requestId === upload.requestId);
    if (index === -1) uploads.push(upload);
    else uploads[index] = upload;
    try {
        window.sessionStorage.setItem(storageKey(owner), JSON.stringify(uploads));
    } catch {
        throw new Error("This tab could not save the PDF upload ID.");
    }
}

async function sha256(input: BufferSource) {
    const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", input));
    return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
}

export async function pdfUploadFingerprint(file: File) {
    const contentHash = await sha256(await file.arrayBuffer());
    // The server also binds the request to the original filename as well as its bytes.
    return sha256(new TextEncoder().encode(JSON.stringify([file.name, contentHash])));
}
