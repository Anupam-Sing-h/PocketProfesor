import json

from app.database import supabase
from app.errors import PublicError, log_failure
from app.prompts.chat_prompt import CHAT_SYSTEM_PROMPT, CHAT_USER_PROMPT
from app.services.ai_service import generate_stream
from app.services.embedding_service import generate_query_embedding
from app.services.vector_store import search_similar_chunks
from app.usage import confirm_chat_saved


async def retrieve_context(
    query: str,
    content_id: str,
    top_k: int = 5
) -> tuple[str, list[dict]]:
    """
    Retrieve relevant context for a query.
    Returns: (assembled_context_string, source_chunks)
    """
    # 1. Generate query embedding (using retrieval_query task type)
    query_embedding = await generate_query_embedding(query)

    # 2. Search for similar chunks
    similar_chunks = await search_similar_chunks(
        query_embedding=query_embedding,
        content_id=content_id,
        match_count=top_k
    )

    # 3. Assemble context string with source markers
    context_parts = []
    sources = []
    for i, chunk in enumerate(similar_chunks):
        context_parts.append(f"[Source {i+1}]: {chunk['chunk_text']}")
        sources.append({
            "chunk_index": chunk.get("chunk_index", i),
            "text_preview": chunk["chunk_text"][:100] + "...",
            "similarity": chunk.get("similarity", 0)
        })

    assembled_context = "\n\n".join(context_parts)
    return assembled_context, sources

async def get_formatted_chat_history(
    content_id: str,
    session_id: str,
    last_n: int = 10
) -> str:
    """Fetch and format recent chat history for context."""
    result = supabase.table("chat_history") \
        .select("role, message") \
        .eq("content_id", content_id) \
        .eq("session_id", session_id) \
        .order("created_at", desc=True).order("request_id", desc=True).order("role").order("id", desc=True) \
        .limit(last_n) \
        .execute()

    if not result.data:
        return "No previous conversation."

    history_parts = []
    for msg in reversed(result.data):
        role = "User" if msg["role"] == "user" else "Assistant"
        history_parts.append(f"{role}: {msg['message']}")

    return "\n".join(history_parts)

FAILURES = {
    "storage": "Could not confirm that the conversation was saved.",
    "retrieval": "Could not search this document.",
    "generation": "The assistant stopped before finishing the reply.",
}


async def rag_chat_stream(content_id: str, message: str, session_id: str, request_id: str):
    turn = {"content_id": content_id, "session_id": session_id, "request_id": request_id}
    stage = "storage"
    try:
        saved = supabase.table("chat_history").select("role,message,sources").match(turn).execute()
        if saved.data:
            pair = {row["role"]: row for row in saved.data}
            if pair["user"]["message"] != message:
                raise ValueError("Request already used")
            answer = pair["assistant"]["message"]
            sources = pair["assistant"]["sources"]
            yield json.dumps({"type": "chunk", "content": answer})
        else:
            stage = "retrieval"
            context, sources = await retrieve_context(message, content_id)
            if not sources:
                answer = "No matching passages found."
                yield json.dumps({"type": "chunk", "content": answer})
            else:
                stage = "storage"
                history = await get_formatted_chat_history(content_id, session_id)
                stage = "generation"
                system = CHAT_SYSTEM_PROMPT.format(context=context, chat_history=history)
                user = CHAT_USER_PROMPT.format(message=message)
                answer = ""
                async for chunk in generate_stream(system, user, temperature=0.7):
                    answer += chunk
                    yield json.dumps({"type": "chunk", "content": chunk})
                if not answer.strip():
                    raise ValueError("Empty reply")

            stage = "storage"
            written = supabase.table("chat_history").insert([
                {**turn, "role": "user", "message": message, "sources": []},
                {**turn, "role": "assistant", "message": answer, "sources": sources},
            ]).execute()
            if len(written.data) != 2:
                raise ValueError("Incomplete write")
    except PublicError as exc:
        yield json.dumps({"type": "error", "code": exc.code or stage, "message": exc.detail})
        return
    except Exception as exc:
        log_failure(f"Chat {stage}", exc)
        yield json.dumps({"type": "error", "code": stage, "message": FAILURES[stage]})
        return

    confirm_chat_saved()
    yield json.dumps({"type": "sources", "sources": sources})
    yield json.dumps({"type": "done"})
