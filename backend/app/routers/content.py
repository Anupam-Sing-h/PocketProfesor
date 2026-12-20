import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, UploadFile

from app.config import settings
from app.database import AccountRoute, supabase
from app.errors import PublicError, log_failure
from app.limits import PDF_MAX_BYTES, check_transcript_size
from app.models.schemas import (
    ContentListResponse,
    ContentResponse,
    ProcessVideoRequest,
    ProcessVideoResponse,
    ProcessVideoWithTranscriptRequest,
)
from app.services import (
    chunking_service,
    embedding_service,
    pdf_service,
    vector_store,
    youtube_service,
)
from app.services.ai_service import translate_text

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
        data = await pdf_service.extract_pdf_text(file_bytes, filename)
        supabase.table("contents").update({
            "title": data["title"],
            "raw_text": data["full_text"],
            "page_count": data["page_count"],
        }).eq("id", content_id).execute()
        chunks = chunking_service.chunk_text_with_pages(data["pages"])
        embeddings = await embedding_service.generate_embeddings_batch([c["chunk_text"] for c in chunks])
        await vector_store.store_chunks(content_id, chunks, embeddings)
        supabase.table("contents").update({"status": "ready"}).eq("id", content_id).execute()
    except Exception as exc:
        mark_processing_failed(content_id, exc)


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
async def process_pdf(background_tasks: BackgroundTasks, file: Annotated[UploadFile, File()]):
    """Process an uploaded PDF file."""
    file_bytes = await file.read(PDF_MAX_BYTES + 1)
    if len(file_bytes) > PDF_MAX_BYTES:
        raise PublicError(413, f"PDF exceeds {settings.pdf_mib} MiB.", code="pdf_too_large")
    filename = file.filename or ""
    await pdf_service.validate_pdf(file_bytes, filename)

    content_id = str(uuid.uuid4())
    title = "Processing PDF..."
    supabase.table("contents").insert({
        "id": content_id,
        "title": title,
        "source_type": "pdf",
        "status": "processing",
        "raw_text": "",
    }).execute()
    background_tasks.add_task(process_pdf_task, content_id, file_bytes, filename)
    return {"content_id": content_id, "title": title, "status": "processing"}


@router.get("/contents", response_model=ContentListResponse)
async def list_contents():
    """List all processed content."""
    result = supabase.table("contents").select("*").order("created_at", desc=True).execute()
    return {"contents": result.data}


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
