import asyncio
import math

from google import genai
from google.genai import types

from app.config import settings
from app.errors import PublicError, log_failure
from app.services.synthetic import synthetic_client
from app.usage import PROVIDER_TIMEOUT_MS, provider_attempt, token_estimate

client = synthetic_client if settings.synthetic else genai.Client(
    api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=PROVIDER_TIMEOUT_MS)
) if settings.gemini_api_key else None

MAX_EMBEDDING_INPUT_BYTES = 16_000


async def _embed(contents: str | list[str], task_type: str, *, pdf_batch: int | None = None):
    texts = [contents] if isinstance(contents, str) else contents
    if any(len(text.encode("utf-8")) > MAX_EMBEDDING_INPUT_BYTES for text in texts):
        raise PublicError(413, "A passage is too large to index.", code="embedding_input_too_large")
    async with provider_attempt(token_estimate(*texts), pdf_batch=pdf_batch,
                                model=settings.embedding_model, embedding_inputs=len(texts)) as record:
        response = client.models.embed_content(
            model=settings.embedding_model,
            contents=contents,
            config=types.EmbedContentConfig(task_type=task_type),
        )
        embeddings = response.embeddings or []
        statistics = [getattr(embedding, "statistics", None) for embedding in embeddings]
        counts = [getattr(stats, "token_count", None) for stats in statistics]
        if len(counts) == len(texts) and all(
            type(count) in (int, float) and math.isfinite(count) and count > 0 for count in counts
        ):
            record(sum(math.ceil(count) for count in counts))
        if any(getattr(stats, "truncated", False) is True for stats in statistics):
            raise PublicError(413, "A passage is too large to index.", code="embedding_input_too_large")
        return embeddings


async def generate_pdf_batch(texts: list[str], first_chunk: int) -> list[list[float]]:
    embeddings = await _embed(texts, "RETRIEVAL_DOCUMENT", pdf_batch=first_chunk)
    vectors = [embedding.values[:768] for embedding in embeddings]
    if len(vectors) != len(texts) or any(len(vector) != 768 for vector in vectors):
        raise PublicError(502, "A PDF embedding batch was incomplete.", code="pdf_embedding_incomplete")
    return vectors


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 100) -> list[str]:
    """Splits text into overlapping chunks."""
    if not text:
        return []
    
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start += chunk_size - overlap
    return chunks

async def generate_embedding(text: str) -> list[float]:
    """Generate a single embedding using modern SDK."""
    try:
        embeddings = await _embed(text, "RETRIEVAL_DOCUMENT")
        # Ensure it's a flat list, and truncate to 768 dimensions
        emb = embeddings[0].values
        return emb[:768]
    except Exception as exc:
        log_failure("Gemini embedding", exc)
        raise

async def generate_embeddings_batch(texts: list[str], batch_size: int = 20) -> list[list[float]]:
    """Generate embeddings for a batch of texts using modern SDK."""
    if not texts:
        return []
        
    all_embeddings = []
    try:
        # Process in chunks to avoid API limits
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            embeddings = await _embed(batch, "RETRIEVAL_DOCUMENT")
            
            # Extract and truncate each embedding to 768 dimensions
            emb_list = [e.values[:768] for e in embeddings]
            all_embeddings.extend(emb_list)
            
            # Rate limiting: sleep 100ms between batches
            if i + batch_size < len(texts):
                await asyncio.sleep(0.1)
                
        return all_embeddings
    except Exception as exc:
        log_failure("Gemini batch embedding", exc)
        raise

async def generate_query_embedding(text: str) -> list[float]:
    """Generate embedding for search query using modern SDK."""
    try:
        emb = (await _embed(text, "RETRIEVAL_QUERY"))[0].values
        return emb[:768]
    except Exception as exc:
        log_failure("Gemini query embedding", exc)
        raise
