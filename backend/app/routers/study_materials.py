import json
from uuid import UUID

from fastapi import APIRouter

from app.database import AccountRoute, supabase
from app.errors import PublicError
from app.limits import STUDY_MATERIAL_PATH
from app.models.study_materials import (
    KnowledgeGraph,
    MaterialKind,
    MaterialRequest,
    MindMap,
    Notes,
    ScheduleOutline,
    ScheduleRequest,
)
from app.prompts.study_material_prompt import (
    KNOWLEDGE_GRAPH_SCHEMA,
    MIND_MAP_SCHEMA,
    NOTES_SCHEMA,
    SCHEDULE_SCHEMA,
    STUDY_MATERIAL_SYSTEM,
)
from app.services.ai_service import generate_structured_json
from app.usage import publish_study_material

router = APIRouter(route_class=AccountRoute)
SCHEMAS = {"notes": NOTES_SCHEMA, "schedule": SCHEDULE_SCHEMA, "mind-map": MIND_MAP_SCHEMA,
           "knowledge-graph": KNOWLEDGE_GRAPH_SCHEMA}


def validate_material(request: MaterialRequest, output: object) -> tuple[dict, set[int]]:
    if isinstance(request, ScheduleRequest):
        outline = ScheduleOutline.model_validate(output)
        preferences = request.preferences
        if len(outline.sessions) != preferences.session_count:
            raise ValueError("Incomplete schedule")
        data = {"title": outline.title, "preferences": preferences.model_dump(mode="json"), "sessions": [
            {**task.model_dump(), "date": day.isoformat(), "minutes": preferences.minutes}
            for day, task in zip(preferences.session_dates(), outline.sessions, strict=True)
        ]}
        return data, {source for session in outline.sessions for source in session.task.sources}
    if request.kind == "mind-map":
        mind_map = MindMap.model_validate(output)
        topics = [topic for branch in mind_map.branches for topic in [branch, *branch.children]]
        sources = set(mind_map.root.sources) | {source for topic in topics for source in topic.explanation.sources}
        return mind_map.model_dump(), sources
    if request.kind == "knowledge-graph":
        graph = KnowledgeGraph.model_validate(output)
        statements = [concept.explanation for concept in graph.concepts] + [edge.evidence for edge in graph.relationships]
        return graph.model_dump(), {source for statement in statements for source in statement.sources}
    notes = Notes.model_validate(output)
    return notes.model_dump(), {source for section in notes.sections for point in section.points for source in point.sources}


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
    context = {"passages": [{"source": row["chunk_index"], "excerpt": row["excerpt"]} for row in passages]}
    if isinstance(request, ScheduleRequest):
        context["preferences"] = request.preferences.model_dump(include={"goal", "minutes", "session_count"})
    output = await generate_structured_json(
        STUDY_MATERIAL_SYSTEM.format(kind=request.kind, schema=SCHEMAS[request.kind]), json.dumps(context),
    )
    if output == {"insufficient_source": True}:
        raise PublicError(422, "The source passages do not support this study material.", code="insufficient_source")
    try:
        data, sources = validate_material(request, output)
    except ValueError:
        raise PublicError(502, "Generated study material was incomplete or invalid.") from None
    if not sources <= evidence.keys():
        raise PublicError(502, "Generated study material cited an unavailable source passage.")
    payload = {
        "kind": request.kind,
        "data": data,
        "evidence": {str(source): evidence[source] for source in sorted(sources)},
        "coverage": {"sampled": len(passages), "total": passages[0]["total_passages"],
                     "shortened": sum(row["shortened"] for row in passages)},
    }
    version = await publish_study_material(request.content_id, request.kind, payload, sorted(payload["evidence"].values()))
    return {"version": str(version), **payload}
