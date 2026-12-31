"""Keep the graph example valid and explicit about intermediate actors."""
from json import JSONDecoder

from app.models.study_materials import KnowledgeGraph
from app.prompts.study_material_prompt import (
    KNOWLEDGE_GRAPH_SCHEMA,
    STUDY_MATERIAL_SYSTEM,
)


def test_prompt_demonstrates_both_steps_through_the_named_actor():
    sample, _ = JSONDecoder().raw_decode(KNOWLEDGE_GRAPH_SCHEMA)
    graph = KnowledgeGraph.model_validate(sample)
    assert {concept.id for concept in graph.concepts} == {"intake", "sorter", "packing-line"}
    assert [(edge.source, edge.target, edge.evidence.sources) for edge in graph.relationships] == [
        ("intake", "sorter", [0]),
        ("sorter", "packing-line", [1]),
    ]
    prompt = STUDY_MATERIAL_SYSTEM.format(kind="knowledge-graph", schema=KNOWLEDGE_GRAPH_SCHEMA)
    assert "include each direct step" in prompt
    assert "Use the actual passages" in prompt
