from fastapi import APIRouter

from app.database import AccountRoute, supabase
from app.errors import PublicError
from app.models.schemas import FlashcardSetResponse, GenerateRequest
from app.prompts.flashcard_prompt import FLASHCARD_SYSTEM_PROMPT, FLASHCARD_USER_PROMPT
from app.services.ai_service import generate_structured_json
from app.services.study_sets import activate, find_version, source_text

router = APIRouter(route_class=AccountRoute)


def read_deck(content_id: str, version: str | None):
    if not version:
        raise PublicError(404, "No flashcards found. Generate them first.")
    cards = supabase.table("flashcards").select("*").eq("version_id", version).order("order_index").execute()
    return {"flashcards": cards.data, "content_id": content_id, "version_id": version}


@router.post("/generate-flashcards", response_model=FlashcardSetResponse)
async def generate_flashcards(request: GenerateRequest):
    version = find_version(supabase, request.content_id, "flashcards", request.request_id)
    if not version:
        text = source_text(supabase, request.content_id)
        output = await generate_structured_json(
            FLASHCARD_SYSTEM_PROMPT.format(count=12),
            FLASHCARD_USER_PROMPT.format(count=12, content=text),
            temperature=0.3,
        )
        version = activate(supabase, request, "flashcards", output)
    return read_deck(request.content_id, version)


@router.get("/flashcards/{content_id}", response_model=FlashcardSetResponse)
async def get_flashcards(content_id: str):
    return read_deck(content_id, find_version(supabase, content_id, "flashcards"))
