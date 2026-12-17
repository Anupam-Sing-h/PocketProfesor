import { backendFetch, jsonResponse, PDF_MAX_BYTES, proxyError, readBody, RequestError, verifyUploadSession } from "@/lib/api-proxy";

export async function POST(request: Request) {
    const fallback = "Failed to process PDF";
    try {
        await verifyUploadSession(request);
        const body = await readBody(request, PDF_MAX_BYTES + 64 * 1024);
        const contentType = request.headers.get("content-type") ?? "";
        const formData = await new Response(body, { headers: { "Content-Type": contentType } })
            .formData()
            .catch(() => { throw new RequestError("Expected a multipart PDF upload", 400); });
        const file = formData.get("file");
        if (!(file instanceof File)) throw new RequestError("A PDF file is required", 400);
        if (file.size > PDF_MAX_BYTES) {
            throw new RequestError("PDF files must be 20 MiB or smaller.", 413, "pdf_too_large");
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
