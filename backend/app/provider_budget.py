"""Gross Gemini Developer API reservation bounds in billionths of a US dollar."""

from app.errors import PublicError

# Standard pricing and model token limits reviewed on 2026-12-29.
# Use the model ceilings, including the full output ceiling for thinking.
GENERATION_MODEL = "gemini-3.5-flash-lite"
GENERATION_BOUND = 1_048_576 * 300 + 65_536 * 2_500
EMBEDDING_MODEL = "models/gemini-embedding-001"
EMBEDDING_BOUND_PER_INPUT = 2_048 * 150


def reservation_cost(model: str | None, embedding_inputs: int | None) -> int:
    if model == GENERATION_MODEL and embedding_inputs is None:
        return GENERATION_BOUND
    if model == EMBEDDING_MODEL and embedding_inputs is not None and embedding_inputs > 0:
        return embedding_inputs * EMBEDDING_BOUND_PER_INPUT
    raise PublicError(503, "This provider operation has no verified price.", code="provider_price_unavailable")
