from typing import Literal
from uuid import UUID

from pydantic import ValidationError
from supabase import Client

from app.errors import PublicError
from app.models.schemas import GeneratedDeck, GeneratedQuiz, GenerateRequest

Kind = Literal["flashcards", "quiz"]


def find_version(db: Client, content_id: str, kind: Kind, request_id: UUID | None = None) -> str | None:
    query = db.table("study_versions").select("id,active").eq("content_id", content_id).eq("kind", kind)
    if request_id:
        query = query.eq("request_id", str(request_id))
    else:
        query = query.eq("active", "true")
    versions = query.execute().data
    if request_id and versions and not versions[0]["active"]:
        return find_version(db, content_id, kind)
    return versions[0]["id"] if versions else None


def source_text(db: Client, content_id: str) -> str:
    rows = db.table("contents").select("raw_text,status").eq("id", content_id).execute().data
    if not rows:
        raise PublicError(404, "Content not found")
    if rows[0]["status"] != "ready":
        raise PublicError(400, "Content is still processing")
    return rows[0]["raw_text"][:15000]


def activate(db: Client, request: GenerateRequest, kind: Kind, output: object) -> str:
    try:
        if kind == "quiz":
            items = GeneratedQuiz.model_validate(output).questions
        else:
            items = GeneratedDeck.model_validate(output).flashcards
    except ValidationError:
        raise PublicError(502, "The generated set was invalid. Please try again.") from None

    return db.rpc("activate_study_set", {
        "p_content_id": request.content_id,
        "p_kind": kind,
        "p_request_id": str(request.request_id),
        "p_items": [item.model_dump() for item in items],
    }).execute().data
