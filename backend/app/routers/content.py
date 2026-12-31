import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, File, Path, Query, Request, UploadFile
from pydantic import AwareDatetime

from app.config import settings
from app.database import AccountRoute, supabase
from app.errors import PublicError, log_failure
from app.limits import check_transcript_size
from app.models.schemas import (
    ContentListResponse,
    ContentPassageResponse,
    ContentResponse,
    ContentSummaryListResponse,
    ContentSummaryPageResponse,
    ContentSummaryResponse,
    ProcessVideoRequest,
    ProcessVideoResponse,
    ProcessVideoWithTranscriptRequest,
)
from app.services import (
    chunking_service,
    embedding_service,
    pdf_ingestion,
    vector_store,
    youtube_service,
)
from app.services.ai_service import translate_text
from app.usage import pdf_reservation

router = APIRouter(route_class=AccountRoute)


def mark_processing_failed(content_id: str, exc: Exception) -> None:
    log_failure("Content processing", exc)
    try:
        supabase.table("contents").update({"status": "error"}).eq("id", content_id).execute()
    except Exception as status_error:
        log_failure("Recording content processing failure", status_error)


async def process_video_task(content_id: str, url: str):
    """Process a YouTube video transcript in the background."""
    try:
        data = await youtube_service.get_transcript(url)
        supabase.table("contents").update({
            "title": data["title"],
            "raw_text": data["transcript_text"],
            "thumbnail_url": data["thumbnail_url"],
            "duration": data["duration"],
        }).eq("id", content_id).execute()
        chunks = chunking_service.chunk_text(data["transcript_text"])
        embeddings = await embedding_service.generate_embeddings_batch([c["chunk_text"] for c in chunks])
        await vector_store.store_chunks(content_id, chunks, embeddings)
        supabase.table("contents").update({"status": "ready"}).eq("id", content_id).execute()
    except Exception as exc:
        mark_processing_failed(content_id, exc)


async def process_pdf_task(content_id: str, file_bytes: bytes, filename: str):
    """Process an uploaded PDF in the background."""
    try:
        await pdf_ingestion.process(content_id, file_bytes, filename)
    except Exception as exc:
        log_failure("PDF processing", exc)
        try:
            await pdf_ingestion.write_checkpoint("fail")
        except Exception as status_error:
            log_failure("Recording PDF processing failure", status_error)


@router.post("/process-video", response_model=ProcessVideoResponse)
async def process_video(request: ProcessVideoRequest, background_tasks: BackgroundTasks):
    """Process a YouTube video URL."""
    try:
        youtube_service.extract_video_id(request.url)
    except ValueError:
        raise PublicError(400, "Invalid YouTube URL.") from None

    content_id = str(uuid.uuid4())
    title = "Processing..."
    supabase.table("contents").insert({
        "id": content_id,
        "title": title,
        "source_type": "youtube",
        "source_url": request.url,
        "status": "processing",
        "raw_text": "",
    }).execute()
    background_tasks.add_task(process_video_task, content_id, request.url)
    return {"content_id": content_id, "title": title, "status": "processing"}


async def process_transcript_task(content_id: str, transcript_text: str, language_code: str = "en"):
    """Translate, chunk and embed a pre-fetched transcript in the background."""
    try:
        if "en" not in language_code.lower():
            transcript_text = await translate_text(
                text=transcript_text, source_lang=language_code, target_lang="English"
            )
            check_transcript_size(len(transcript_text))
            supabase.table("contents").update({"raw_text": transcript_text}).eq("id", content_id).execute()
        chunks = chunking_service.chunk_text(transcript_text)
        embeddings = await embedding_service.generate_embeddings_batch([c["chunk_text"] for c in chunks])
        await vector_store.store_chunks(content_id, chunks, embeddings)
        supabase.table("contents").update({"status": "ready"}).eq("id", content_id).execute()
    except Exception as exc:
        mark_processing_failed(content_id, exc)


@router.post("/process-video-with-transcript", response_model=ProcessVideoResponse)
async def process_video_with_transcript(
    request: ProcessVideoWithTranscriptRequest,
    background_tasks: BackgroundTasks,
):
    """Process a YouTube video with a pre-fetched transcript."""
    check_transcript_size(len(request.transcript_text))
    if not request.transcript_text.strip():
        raise PublicError(400, "Transcript text is empty.")

    content_id = str(uuid.uuid4())
    supabase.table("contents").insert({
        "id": content_id,
        "title": request.title,
        "source_type": "youtube",
        "source_url": request.url,
        "status": "processing",
        "raw_text": request.transcript_text,
        "thumbnail_url": None if settings.synthetic else request.thumbnail_url,
        "duration": request.duration,
    }).execute()
    background_tasks.add_task(process_transcript_task, content_id, request.transcript_text, request.language_code)
    return {"content_id": content_id, "title": request.title, "status": "processing"}


@router.post("/process-pdf", response_model=ProcessVideoResponse)
async def process_pdf(request: Request, background_tasks: BackgroundTasks, file: Annotated[UploadFile, File()]):
    """Process an uploaded PDF file."""
    # The request dependency validates this file before it atomically reserves the job.
    file_bytes, filename = request.scope["pdf_upload"]
    reservation = pdf_reservation()
    job = reservation.pdf_job
    if job is None:
        raise RuntimeError("The PDF upload has no reserved job")
    if job["status"] == "ready":
        reservation.pdf_ready = True
        return job
    if reservation.replay:
        raise PublicError(409, "The completed PDF is no longer available.")
    background_tasks.add_task(process_pdf_task, job["content_id"], file_bytes, filename)
    return {**job, "status": "processing"}


@router.get("/contents", response_model=ContentListResponse)
async def list_contents():
    """List all processed content."""
    result = supabase.table("contents").select("*").order("created_at", desc=True).execute()
    return {"contents": result.data}


@router.get("/content-summaries", response_model=ContentSummaryListResponse)
async def list_content_summaries(limit: Annotated[int | None, Query(ge=1, le=100)] = None):
    fields = ",".join(ContentSummaryResponse.model_fields)
    query = supabase.table("contents").select(fields).order("created_at", desc=True).order("id", desc=True)
    if limit is not None:
        query = query.limit(limit)
    return {"contents": query.execute().data}


@router.get("/content-summaries/page", response_model=ContentSummaryPageResponse)
async def list_content_summary_page(
    limit: Annotated[int, Query(ge=1, le=50)] = 24,
    q: Annotated[str, Query(max_length=160)] = "",
    source_type: Literal["pdf", "youtube"] | None = None,
    before_created_at: AwareDatetime | None = None,
    before_id: uuid.UUID | None = None,
):
    if (before_created_at is None) != (before_id is None) or "\0" in q:
        raise PublicError(422, "Check the library filters and try again.")
    rows = supabase.rpc("library_content_page", {
        "p_limit": limit + 1,
        "p_search": q.strip() or None,
        "p_source_type": source_type,
        "p_before_created_at": before_created_at.isoformat() if before_created_at else None,
        "p_before_id": str(before_id) if before_id else None,
    }).execute().data
    contents = rows[:limit]
    next_cursor = {"id": contents[-1]["id"], "created_at": contents[-1]["created_at"]} if len(rows) > limit else None
    return {"contents": contents, "next_cursor": next_cursor}


@router.get("/contents/{content_id}/preview")
async def get_content_preview(content_id: str):
    rows = supabase.table("contents").select("raw_text").eq("id", content_id).execute().data
    if not rows:
        raise PublicError(404, "Content not found")
    return {"text": rows[0]["raw_text"][:400]}


@router.get("/contents/{content_id}/summary", response_model=ContentSummaryResponse)
async def get_content_summary(content_id: str):
    fields = ",".join(ContentSummaryResponse.model_fields)
    rows = supabase.table("contents").select(fields).eq("id", content_id).execute().data
    if not rows:
        raise PublicError(404, "Content not found")
    return rows[0]


@router.get("/contents/{content_id}/passages/{index}", response_model=ContentPassageResponse)
async def get_content_passage(content_id: uuid.UUID, index: Annotated[int, Path(ge=0, le=2_147_483_647)],
                              source_id: uuid.UUID | None = None):
    lesson_id = str(content_id)
    ready = supabase.table("contents").select("id").eq("id", lesson_id).eq("status", "ready").execute().data
    if not ready:
        raise PublicError(404, "Source passage not found.")
    query = supabase.table("chunks").select("chunk_text,metadata").eq("content_id", lesson_id).eq("chunk_index", index)
    if source_id is not None:
        query = query.eq("id", str(source_id))
    rows = query.execute().data
    if not rows:
        raise PublicError(404, "Source passage not found.")
    metadata = rows[0]["metadata"]
    page = metadata.get("source_page") if isinstance(metadata, dict) else None
    return {"text": rows[0]["chunk_text"], "page": page if type(page) is int and page > 0 else None}


@router.get("/contents/{content_id}", response_model=ContentResponse)
async def get_content(content_id: str):
    """Get a specific content item."""
    result = supabase.table("contents").select("*").eq("id", content_id).execute()
    if not result.data:
        raise PublicError(404, "Content not found")
    return result.data[0]


@router.delete("/contents/{content_id}")
async def delete_content(content_id: str):
    """Delete a content item and all associated data."""
    supabase.table("contents").delete().eq("id", content_id).execute()
    return {"status": "deleted"}
