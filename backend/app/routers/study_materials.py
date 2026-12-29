import json
from uuid import UUID

from fastapi import APIRouter
from pydantic import ValidationError

from app.database import AccountRoute, supabase
from app.errors import PublicError
from app.limits import STUDY_MATERIAL_PATH
from app.models.study_materials import MaterialKind, MaterialRequest, Notes
from app.prompts.study_material_prompt import NOTES_SCHEMA, STUDY_MATERIAL_SYSTEM
from app.services.ai_service import generate_structured_json
from app.usage import publish_study_material

router = APIRouter(route_class=AccountRoute)


def find_material(content_id: UUID, kind: MaterialKind, request_id: UUID | None = None):
    query = (supabase.table("study_materials").select("id,payload").eq("content_id", str(content_id))
             .eq("kind", kind))
    if request_id is not None:
        query = query.eq("request_id", str(request_id))
    rows = query.order("id", desc=True).limit(1).execute().data
    return {"version": str(rows[0]["id"]), **rows[0]["payload"]} if rows else None


@router.get("/study-material/{content_id}/{kind}")
async def get_study_material(content_id: UUID, kind: MaterialKind):
    material = find_material(content_id, kind)
    if material is None:
        raise PublicError(404, "No saved study material found.")
    return material


@router.post(STUDY_MATERIAL_PATH)
async def generate_study_material(request: MaterialRequest):
    saved = find_material(request.content_id, request.kind, request.request_id)
    if saved is not None:
        return saved
    passages = supabase.rpc("study_material_passages", {"p_content_id": str(request.content_id)}).execute().data
    if not passages:
        raise PublicError(422, "This lesson has no source passages to use.", code="insufficient_source")
    evidence = {row["chunk_index"]: row["id"] for row in passages}
    prompt = json.dumps({"passages": [{"source": row["chunk_index"], "excerpt": row["excerpt"]} for row in passages]})
    output = await generate_structured_json(STUDY_MATERIAL_SYSTEM.format(kind=request.kind, schema=NOTES_SCHEMA), prompt)
    if output == {"insufficient_source": True}:
        raise PublicError(422, "The source passages do not support structured notes.", code="insufficient_source")
    try:
        notes = Notes.model_validate(output)
    except ValidationError:
        raise PublicError(502, "Generated notes were incomplete or invalid.") from None
    sources = {source for section in notes.sections for point in section.points for source in point.sources}
    if not sources <= evidence.keys():
        raise PublicError(502, "Generated notes cited an unavailable source passage.")
    payload = {
        "kind": request.kind,
        "data": notes.model_dump(),
        "evidence": {str(source): evidence[source] for source in sorted(sources)},
        "coverage": {"sampled": len(passages), "total": passages[0]["total_passages"],
                     "shortened": sum(row["shortened"] for row in passages)},
    }
    version = await publish_study_material(request.content_id, request.kind, payload, sorted(payload["evidence"].values()))
    return {"version": str(version), **payload}
