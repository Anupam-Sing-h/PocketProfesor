import { pdfMiB } from "@/lib/profile";
import { backendFetch, jsonResponse, PDF_MAX_BYTES, proxyError, readBody, RequestError, verifySession } from "@/lib/api-proxy";

export async function POST(request: Request) {
    const fallback = "Failed to process PDF";
    try {
        await verifySession(request);
        const body = await readBody(request, PDF_MAX_BYTES + 64 * 1024);
        const contentType = request.headers.get("content-type") ?? "";
        const formData = await new Response(body, { headers: { "Content-Type": contentType } })
            .formData()
            .catch(() => { throw new RequestError("Expected a multipart PDF upload", 400); });
        if (formData.getAll("file").length !== 1) throw new RequestError("Expected one PDF", 400);
        const file = formData.get("file");
        if (!(file instanceof File)) throw new RequestError("A PDF file is required", 400);
        if (file.size > PDF_MAX_BYTES) {
            throw new RequestError(`PDF files must be ${pdfMiB} MiB or smaller.`, 413, "pdf_too_large");
        }

        const response = await backendFetch(request, "/process-pdf", {
            method: "POST",
            headers: { "Content-Type": contentType },
            body,
        });
        return await jsonResponse(response, fallback);
    } catch (error) {
        return proxyError(error, fallback);
    }
}
