from fastapi import APIRouter
from pydantic import BaseModel

from app.database import AccountRoute, supabase
from app.errors import PublicError
from app.models.schemas import ContentSummaryResponse

router = APIRouter(route_class=AccountRoute)

class StudyProgressResponse(BaseModel):
    content_id: str
    flashcards_reviewed: int
    quiz_score: float  # stored as FLOAT (percentage, e.g. 37.5)
    quiz_attempts: int

class FlashcardReviewedResponse(BaseModel):
    status: str
    flashcards_reviewed: int


class StudyOverviewResponse(BaseModel):
    content: ContentSummaryResponse
    flashcard_count: int
    quiz_count: int
    chat_count: int
    progress: StudyProgressResponse


def read_study_progress(content_id: str):
    result = supabase.table("study_progress") \
        .select("flashcards_reviewed,quiz_score,quiz_attempts") \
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


@router.get("/study-progress/{content_id}", response_model=StudyProgressResponse)
async def get_study_progress(content_id: str):
    return read_study_progress(content_id)


@router.get("/study-overview/{content_id}", response_model=StudyOverviewResponse)
async def get_study_overview(content_id: str):
    fields = ",".join(ContentSummaryResponse.model_fields)
    rows = supabase.table("contents").select(fields).eq("id", content_id).execute().data
    if not rows:
        raise PublicError(404, "Content not found")

    content = rows[0]
    result = {
        "content": content,
        "flashcard_count": 0,
        "quiz_count": 0,
        "chat_count": 0,
        "progress": {"content_id": content_id, "flashcards_reviewed": 0, "quiz_score": 0, "quiz_attempts": 0},
    }
    if content["status"] != "ready":
        return result

    versions = supabase.table("study_versions").select("id,kind").eq("content_id", content_id) \
        .eq("active", "true").execute().data
    active = {row["kind"]: row["id"] for row in versions}
    for kind, table, field in (("flashcards", "flashcards", "flashcard_count"), ("quiz", "quizzes", "quiz_count")):
        if kind in active:
            result[field] = supabase.table(table).select("id", count="exact").eq("version_id", active[kind]) \
                .eq("content_id", content_id).limit(1).execute().count
    result["chat_count"] = supabase.table("chat_history").select("id", count="exact").eq("content_id", content_id) \
        .eq("role", "user").limit(1).execute().count
    result["progress"] = read_study_progress(content_id)
    return result


@router.post("/study-progress/{content_id}/flashcard-reviewed", response_model=FlashcardReviewedResponse)
async def update_flashcard_progress(content_id: str):
    count = supabase.rpc("review_flashcard", {"p_content_id": content_id}).execute().data
    if count is None:
        raise PublicError(404, "Content not found.")
    return {"status": "success", "flashcards_reviewed": count}
