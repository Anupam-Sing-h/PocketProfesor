import pytest

from app.errors import PublicError
from app.models.schemas import GeneratedDeck, GeneratedQuiz
from app.models.study_materials import KnowledgeGraph, MindMap, Notes, ScheduleOutline
from app.prompts.chat_prompt import CHAT_SYSTEM_PROMPT
from app.services.synthetic import chat_answer, material_response, study_set
from app.services.synthetic_lessons import COORDINATES, FILTERS, LESSONS


@pytest.mark.parametrize("lesson", LESSONS)
def test_pilot_outputs_follow_the_supplied_lesson(lesson):
    # Passages may be returned out of order and use nonconsecutive source IDs.
    context = {"passages": [{"source": 12, "excerpt": lesson.pages[1]},
                            {"source": 4, "excerpt": lesson.pages[0]}],
               "preferences": {"session_count": 3}}
    notes = Notes.model_validate(material_response("notes", context))
    schedule = ScheduleOutline.model_validate(material_response("schedule", context))
    mind_map = MindMap.model_validate(material_response("mind-map", context))
    graph = KnowledgeGraph.model_validate(material_response("knowledge-graph", context))
    assert notes.sections[0].points[0].sources == [4]
    assert notes.sections[1].points[0].sources == [12]
    assert len({session.task.text for session in schedule.sessions}) == 3
    assert mind_map.branches[0].explanation.text != mind_map.branches[0].children[0].explanation.text
    assert graph.relationships[0].evidence.sources == [4, 12]
    assert graph.relationships[0].evidence.text == lesson.explanation
    text = "\n".join(lesson.pages)
    cards = GeneratedDeck.model_validate(study_set("flashcards", text))
    quiz = GeneratedQuiz.model_validate(study_set("quiz", text))
    assert len(cards.flashcards) == 12
    assert len(quiz.questions) == 8
    assert [row.options.index(row.correct_answer) for row in quiz.questions] == [0, 3, 2, 1] * 2
    assert cards.flashcards[0].back == quiz.questions[0].correct_answer


def test_retrieval_context_and_unrelated_questions_do_not_invent_answers():
    def system_for(lesson):
        context = "\n\n".join(f"[Source {i}]: {page}" for i, page in enumerate(lesson.pages, 1))
        return CHAT_SYSTEM_PROMPT.format(context=context, chat_history="No conversation.")

    axes = system_for(COORDINATES)
    filters = system_for(FILTERS)
    assert "three units right" in chat_answer(axes, "Plot (3, 2).")
    assert "cannot clog" in chat_answer(filters, "Explain the filter sequence.")
    assert chat_answer(filters, "What is the first action if leaves bypass the screen?") == "Stop the flow"
    assert "couldn't find" in chat_answer(filters, "Who invented the telephone?")
    without_both_pages = CHAT_SYSTEM_PROMPT.format(
        context=COORDINATES.pages[0], chat_history="User: " + COORDINATES.pages[1],
    )
    assert "couldn't find" in chat_answer(without_both_pages, "Plot (3, 2).")


def test_missing_evidence_and_thin_dummy_text_fail_without_placeholders():
    context = {"passages": [{"source": 4, "excerpt": COORDINATES.pages[0]},
                            {"source": 12, "excerpt": FILTERS.pages[1]}]}
    assert material_response("knowledge-graph", context) == {"insufficient_source": True}
    with pytest.raises(PublicError) as exc:
        study_set("quiz", "Axes.")
    assert exc.value.code == "insufficient_source"
    quiz = GeneratedQuiz.model_validate(study_set("quiz", "A square has four equal sides and four right angles."))
    assert all(item.correct_answer.casefold() in "a square has four equal sides and four right angles." for item in quiz.questions)
