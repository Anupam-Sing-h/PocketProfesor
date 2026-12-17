from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.routers import content
from app.services import chunking_service, youtube_service
from tests.conftest import FakeSupabase


def test_extract_video_id():
    """Test YouTube URL extraction with various formats."""
    valid_urls = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://www.youtube.com/embed/dQw4w9WgXcQ",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com/shorts/dQw4w9WgXcQ"
    ]
    
    for url in valid_urls:
        assert youtube_service.extract_video_id(url) == "dQw4w9WgXcQ"
        
    with pytest.raises(ValueError):
        youtube_service.extract_video_id("https://example.com/not-youtube")


@pytest.mark.parametrize(
    "url",
    [
        "https://youtu.be/--4A0Yatjhc?si=synthetic",
        "https://youtu.be/--4A0Yatjhc",
        "https://www.youtube.com/watch?v=--4A0Yatjhc",
    ],
)
def test_extract_video_id_with_leading_hyphens(url):
    assert youtube_service.extract_video_id(url) == "--4A0Yatjhc"


def test_process_video_chunks_and_saves_the_transcript(client, monkeypatch):
    transcript = "A synthetic lesson on photosynthesis."
    fetch = AsyncMock(return_value={
        "title": "Photosynthesis",
        "transcript_text": transcript,
        "thumbnail_url": "https://images.example/lesson.jpg",
        "duration": "0:08",
    })
    embed = Mock(return_value=SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.25] * 1024)],
    ))
    store = AsyncMock()
    db = FakeSupabase({"contents": [{"id": "other-content", "status": "ready"}]})
    monkeypatch.setattr(content, "supabase", db)
    monkeypatch.setattr(youtube_service, "get_transcript", fetch)
    monkeypatch.setattr(content.embedding_service, "client", SimpleNamespace(
        models=SimpleNamespace(embed_content=embed),
    ))
    monkeypatch.setattr(content.vector_store, "store_chunks", store)

    url = "https://youtu.be/AbCdEfGhIjK"
    response = client.post("/process-video", json={"url": url})

    assert response.status_code == 200
    content_id = response.json()["content_id"]
    assert response.json()["status"] == "processing"
    fetch.assert_awaited_once_with(url)
    embed.assert_called_once()
    assert embed.call_args.kwargs["contents"] == [transcript]
    stored_id, chunks, stored_embeddings = store.await_args.args
    assert stored_id == content_id
    assert [chunk["chunk_text"] for chunk in chunks] == [transcript]
    assert stored_embeddings == [[0.25] * 768]
    assert db.rows["contents"][0] == {"id": "other-content", "status": "ready"}
    assert db.rows["contents"][1]["status"] == "ready"
    assert db.rows["contents"][1]["raw_text"] == transcript

def test_chunk_text_boundaries():
    """Test chunking logic with known text."""
    text = "Sentence one. Sentence two. Sentence three. Sentence four."
    # With chunk_size=30, "Sentence one. Sentence two. " is ~26 chars
    chunks = chunking_service.chunk_text(text, chunk_size=30, chunk_overlap=5)
    
    assert len(chunks) > 1
    assert "Sentence one." in chunks[0]["chunk_text"]
    assert chunks[0]["chunk_index"] == 0
    assert "start_char" in chunks[0]["metadata"]
    
def test_chunk_text_with_pages():
    """Test page-aware chunking for PDFs."""
    pages = [
        {"page_num": 1, "text": "Page one content."},
        {"page_num": 2, "text": "Page two content."}
    ]
    chunks = chunking_service.chunk_text_with_pages(pages, chunk_size=1000)
    
    assert len(chunks) == 2
    assert chunks[0]["metadata"]["source_page"] == 1
    assert chunks[1]["metadata"]["source_page"] == 2
    assert chunks[1]["chunk_index"] == 1
