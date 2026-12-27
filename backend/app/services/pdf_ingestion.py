"""Resume an owner-scoped PDF import from its committed embedding batches."""

from starlette.concurrency import run_in_threadpool

from app import usage
from app.database import supabase
from app.errors import PublicError
from app.services import chunking_service, embedding_service, pdf_service

# Smaller than the insert limit in store_chunks so each checkpoint is one transaction.
BATCH_SIZE = 20


async def write_checkpoint(action: str, payload: dict | None = None) -> None:
    await run_in_threadpool(usage._pdf_checkpoint, usage.pdf_reservation(), action, payload)


def batch_committed(content_id: str, first: int, chunks: list[dict]) -> bool:
    rows = (
        supabase.table("chunks").select("chunk_index,chunk_text,metadata")
        .eq("content_id", content_id).gte("chunk_index", first).lt("chunk_index", first + len(chunks))
        .not_.is_("embedding", "null").order("chunk_index").execute().data
    )
    if rows and rows != chunks:
        raise PublicError(409, "The PDF checkpoint is incomplete or no longer matches the upload.",
                          code="pdf_checkpoint_conflict")
    return bool(rows)


async def process(content_id: str, file_bytes: bytes, filename: str) -> None:
    data = await pdf_service.extract_pdf_text(file_bytes, filename)
    chunks = chunking_service.chunk_text_with_pages(data["pages"])
    if not chunks:
        raise PublicError(400, "PDF contains no extractable text.")
    await write_checkpoint("metadata", {
        "title": data["title"], "raw_text": data["full_text"],
        "page_count": data["page_count"],
    })

    for first in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[first:first + BATCH_SIZE]
        if not batch_committed(content_id, first, batch):
            embeddings = await embedding_service.generate_pdf_batch([chunk["chunk_text"] for chunk in batch], first)
            await write_checkpoint("batch", {
                "first_chunk": first,
                "chunks": [{**chunk, "embedding": embedding} for chunk, embedding in zip(batch, embeddings, strict=True)],
            })

    await write_checkpoint("publish", {"chunk_count": len(chunks)})
    usage.pdf_reservation().pdf_ready = True
