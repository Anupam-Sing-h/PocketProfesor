from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.database import AccountRoute, supabase
from app.errors import PublicError
from app.models.schemas import (
    GenerateRequest,
    QuizAnswerRequest,
    QuizEvaluationResponse,
    QuizResponse,
)
from app.prompts.quiz_prompt import QUIZ_SYSTEM_PROMPT, QUIZ_USER_PROMPT
from app.services.ai_service import generate_structured_json
from app.services.study_sets import activate, find_version, source_text

router = APIRouter(route_class=AccountRoute)


class QuizReviewCardRequest(BaseModel, extra="forbid"):
    content_id: UUID
    version_id: UUID
    question_id: int = Field(strict=True, gt=0, le=2**63 - 1)


class QuizReviewCardResponse(BaseModel):
    status: Literal["added", "already_added"]


@router.post("/quiz/review-card", response_model=QuizReviewCardResponse)
def add_review_card(request: QuizReviewCardRequest):
    status = supabase.rpc("add_quiz_review_card", {
        f"p_{field}": value for field, value in request.model_dump(mode="json").items()
    }).execute().data
    if status == "missing":
        raise PublicError(404, "Missed quiz question not found.")
    return {"status": status}


def read_quiz(content_id: str, version: str | None):
    if not version:
        raise PublicError(404, "No quiz found. Generate one first.")
    questions = (
        supabase.table("quizzes").select("id,question,options")
        .eq("version_id", version).order("order_index").execute().data
    )
    attempts = (
        supabase.table("quiz_attempts").select("result").eq("version_id", version)
        .order("id", desc=True).limit(1).execute().data
    )
    return {
        "questions": questions,
        "content_id": content_id,
        "version_id": version,
        "latest_result": attempts[0]["result"] if attempts else None,
    }


@router.post("/generate-quiz", response_model=QuizResponse)
async def generate_quiz(request: GenerateRequest):
    version = find_version(supabase, request.content_id, "quiz", request.request_id)
    if not version:
        text = source_text(supabase, request.content_id)
        output = await generate_structured_json(
            QUIZ_SYSTEM_PROMPT.format(count=8),
            QUIZ_USER_PROMPT.format(count=8, content=text),
            temperature=0.5,
        )
        version = activate(supabase, request, "quiz", output)
    return read_quiz(request.content_id, version)


@router.post("/quiz/evaluate", response_model=QuizEvaluationResponse)
async def evaluate_quiz(request: QuizAnswerRequest):
    grade = supabase.rpc("grade_quiz", {
        "p_content_id": request.content_id,
        "p_version_id": str(request.version_id),
        "p_request_id": str(request.request_id),
        "p_answers": request.model_dump(mode="json")["answers"],
    }).execute().data
    if grade.get("error") == "missing":
        raise PublicError(404, "Quiz version not found.")
    if grade.get("error") == "conflict":
        raise PublicError(409, "This submission already has different answers.")
    if grade.get("error"):
        raise PublicError(422, "Choose one option for every question.")
    return grade


@router.get("/quiz/{content_id}", response_model=QuizResponse)
async def get_quiz(content_id: str):
    return read_quiz(content_id, find_version(supabase, content_id, "quiz"))
