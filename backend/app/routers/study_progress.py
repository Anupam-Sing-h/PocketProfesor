from fastapi import APIRouter
from pydantic import BaseModel

from app.database import AccountRoute, supabase
from app.errors import PublicError

router = APIRouter(route_class=AccountRoute)

class StudyProgressResponse(BaseModel):
    content_id: str
    flashcards_reviewed: int
    quiz_score: float  # stored as FLOAT (percentage, e.g. 37.5)
    quiz_attempts: int

class FlashcardReviewedResponse(BaseModel):
    status: str
    flashcards_reviewed: int

@router.get("/study-progress/{content_id}", response_model=StudyProgressResponse)
async def get_study_progress(content_id: str):
    result = supabase.table("study_progress") \
        .select("*") \
        .eq("content_id", content_id) \
        .execute()

    if not result.data:
        # Return default 0 levels if no progress is found
        return {
            "content_id": content_id,
            "flashcards_reviewed": 0,
            "quiz_score": 0,
            "quiz_attempts": 0
        }
    
    data = result.data[0]
    return {
        "content_id": content_id,
        "flashcards_reviewed": data.get("flashcards_reviewed", 0),
        "quiz_score": data.get("quiz_score", 0),
        "quiz_attempts": data.get("quiz_attempts", 0)
    }

@router.post("/study-progress/{content_id}/flashcard-reviewed", response_model=FlashcardReviewedResponse)
async def update_flashcard_progress(content_id: str):
    count = supabase.rpc("review_flashcard", {"p_content_id": content_id}).execute().data
    if count is None:
        raise PublicError(404, "Content not found.")
    return {"status": "success", "flashcards_reviewed": count}
