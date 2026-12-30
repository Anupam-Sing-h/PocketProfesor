"""Process-local synthetic SDK responses. Durable dispatch totals live in study_usage."""

import hashlib
import json
import re
from collections import Counter
from textwrap import shorten
from threading import Lock
from types import SimpleNamespace as Result

from app.errors import PublicError
from app.prompts.flashcard_prompt import FLASHCARD_SYSTEM_PROMPT
from app.prompts.quiz_prompt import QUIZ_SYSTEM_PROMPT
from app.services.synthetic_lessons import COORDINATES, FILTERS, LESSONS, Lesson


MATERIAL_KINDS = ("notes", "schedule", "mind-map", "knowledge-graph")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
WORD = re.compile(r"\b[^\W\d_][\w-]{2,}\b")
STOP_WORDS = frozenset("and are can for from how into its the then this was what when where which with you your".split())


def normalize(text: str) -> str:
    return " ".join(text.casefold().split())


def matching_lesson(text: str) -> Lesson | None:
    source = normalize(text)
    return next((lesson for lesson in LESSONS if all(normalize(page) in source for page in lesson.pages)), None)


def cited(text: str, *sources: int) -> dict:
    return {"text": text, "sources": list(dict.fromkeys(sources))}


def cycle_sessions(exercises: list[dict], context: dict) -> list[dict]:
    return [exercises[index % len(exercises)] for index in range(context["preferences"]["session_count"])]


def fixture_material(lesson: Lesson, sources: tuple[int, int], kind: str, context: dict) -> dict:
    topics = [
        {"label": topic.label, "explanation": cited(topic.main, source)}
        for topic, source in zip(lesson.topics, sources, strict=True)
    ]
    summary = cited(lesson.explanation, *sources)
    title = lesson.title

    if kind == "notes":
        sections = [
            {"heading": topic.label, "points": [item["explanation"], cited(topic.detail, source)]}
            for topic, item, source in zip(lesson.topics, topics, sources, strict=True)
        ]
        return {"title": title, "sections": [*sections, {"heading": "Putting it together", "points": [summary]}]}
    if kind == "schedule":
        exercises = [
            {"title": f"Practice {topic.label.lower()}", "task": cited(topic.practice, *sources)}
            for topic in lesson.topics
        ]
        exercises.append({"title": "Explain the sequence from memory", "task": cited(
            "Cover the source, sketch the two steps in order, then compare your explanation with both passages.", *sources
        )})
        return {"title": f"{title} study plan", "sessions": cycle_sessions(exercises, context)}
    if kind == "mind-map":
        return {"title": f"{title} topic map", "root": summary, "branches": [
            {**item, "children": [{"label": "Special case", "explanation": cited(topic.detail, source)}]}
            for item, topic, source in zip(topics, lesson.topics, sources, strict=True)
        ]}
    return {"title": f"{title} relationships",
            "concepts": [{"id": f"concept-{i}", **topic} for i, topic in enumerate(topics, 1)],
            "relationships": [{"source": "concept-1", "target": "concept-2",
                               "label": lesson.relationship, "evidence": summary}]}


def extractive_material(kind: str, context: dict) -> dict:
    passages = list({normalize(part["excerpt"]): part for part in context["passages"] if part["excerpt"].strip()}.values())[:4]
    if not passages or kind == "knowledge-graph":
        return {"insufficient_source": True}
    topics = [
        {"label": f"{index}. {shorten(part['excerpt'], width=64, placeholder='…')}",
         "explanation": cited(shorten(part["excerpt"], width=500, placeholder="…"), part["source"])}
        for index, part in enumerate(passages, 1)
    ]
    if kind == "notes":
        return {"title": "Source notes", "sections": [
            {"heading": topic["label"], "points": [topic["explanation"]]} for topic in topics
        ]}
    if kind == "schedule":
        exercises = [
            {"title": f"Recall passage {index}", "task": cited(
                f"Cover the passage and reconstruct this idea in your own words: {topic['label']}",
                *topic["explanation"]["sources"]
            )}
            for index, topic in enumerate(topics, 1)
        ]
        return {"title": "Source recall plan", "sessions": cycle_sessions(exercises, context)}
    return {"title": "Source outline", "root": cited(
        "Work through the source topics below.", *(part["source"] for part in passages)
    ), "branches": [{**topic, "children": []} for topic in topics]}


def material_response(kind: str, context: dict) -> dict:
    excerpts = [(part["source"], normalize(part["excerpt"])) for part in context["passages"]]
    for lesson in LESSONS:
        first, second = (next((source for source, text in excerpts if normalize(page) in text), None)
                         for page in lesson.pages)
        if first is not None and second is not None:
            return fixture_material(lesson, (first, second), kind, context)
    return extractive_material(kind, context)


def source_exercises(text: str) -> list[tuple[str, str, str, str, str]]:
    """Ask exact-word recall for dummy text outside the curated pilot lessons."""
    exercises = {}
    ambiguous = set()
    for sentence in dict.fromkeys(SENTENCE_END.split(" ".join(text.split()))):
        words = {match.group().casefold(): match for match in WORD.finditer(sentence)
                 if match.group().casefold() not in STOP_WORDS}
        if len(words) < 4:
            continue
        for key, match in words.items():
            fragment = sentence[:match.start()] + "___" + sentence[match.end():]
            others = [word for word in words if word != key][:3]
            question = f"Fill in the word used in the source: {fragment}"
            if question in exercises:
                ambiguous.add(question)
            exercises[question] = (question, match.group(), *others)
    exercises = [item for question, item in exercises.items() if question not in ambiguous]
    if not exercises:
        raise PublicError(422, "This dummy source is too short for study questions.", code="insufficient_source")
    return exercises[:12]


def study_set(kind: str, text: str) -> dict:
    lesson = matching_lesson(text)
    items = lesson.questions if lesson else source_exercises(text)
    if kind == "flashcards":
        recall = [row[:2] for row in items]
        if lesson:
            recall.extend(lesson.recall)
        return {"flashcards": [
            {"front": question, "back": answer, "difficulty": "medium" if index >= 8 else "easy"}
            for index, (question, answer) in enumerate(recall)
        ]}
    return {"questions": [
        {"question": question, "options": options[index % 4:] + options[:index % 4],
         "correct_answer": options[0],
         "explanation": lesson.pages[index // 4] if lesson else f"The source uses the word {options[0]}."}
        for index, (question, *options) in enumerate(items[:8])
    ]}


def chat_answer(system: str, question: str) -> str:
    context = system.partition("--- CONTEXT START ---\n")[2].partition("\n--- CONTEXT END ---")[0]
    text = re.sub(r"(?m)^\[Source \d+\]: ", "", context)
    lesson = matching_lesson(text)
    query = normalize(question)
    summary = re.search(r"\b(summarize|summary|main points|main ideas|key definitions)\b", query)
    if lesson and (
        summary
        or lesson is COORDINATES and re.search(r"\b(plot|distinguish|route)\b", query) and ("axes" in query or "3, 2" in query)
        or lesson is FILTERS and re.search(r"\b(sequence|order|protect|clog)\b", query)
    ):
        return lesson.explanation
    if lesson:
        for prompt, answer, *_ in lesson.questions:
            if normalize(prompt).removesuffix("?") == query.removesuffix("?"):
                return answer
    passages = [part.strip() for part in text.split("\n\n") if part.strip()]
    if passages and summary:
        return "\n".join(f"- {shorten(part, width=500, placeholder='…')}" for part in passages[:3])
    return "I couldn't find information about that in the uploaded dummy source."


class SyntheticModels:
    def __init__(self):
        self._calls = Counter()
        self._lock = Lock()

    def counts(self):
        with self._lock:
            return dict(self._calls)

    def _count(self, kind):
        with self._lock:
            self._calls[kind] += 1

    def generate_content(self, *, config, **kwargs):
        prompt = config.system_instruction
        if prompt is None:
            self._count("translation")
            return Result(text="Synthetic translation fixture.", usage_metadata=Result(total_token_count=17))
        if prompt == FLASHCARD_SYSTEM_PROMPT.format(count=12):
            kind = "flashcards"
        elif prompt == QUIZ_SYSTEM_PROMPT.format(count=8):
            kind = "quiz"
        else:
            kind = next((item for item in MATERIAL_KINDS if prompt.startswith(f"Create {item} for the learner")), None)
        if kind is None:
            raise ValueError("Unsupported synthetic operation")
        self._count(kind)
        if kind in MATERIAL_KINDS:
            output = material_response(kind, json.loads(kwargs["contents"]))
        else:
            text = kwargs["contents"].partition("--- CONTENT START ---\n")[2].rpartition("\n--- CONTENT END ---")[0]
            output = study_set(kind, text)
        return Result(text=json.dumps(output), usage_metadata=Result(total_token_count=17))

    def embed_content(self, *, contents, **kwargs):
        self._count("embedding")
        items = [contents] if isinstance(contents, str) else contents
        embeddings = []
        for item in items:
            values = [0.0] * 768
            values[0] = 1.0
            values[1 + int.from_bytes(hashlib.sha256(item.encode()).digest()[:2]) % 767] = 0.1
            embeddings.append(Result(values=values, statistics=Result(token_count=4)))
        return Result(embeddings=embeddings)

    def generate_content_stream(self, *, config, contents, **kwargs):
        self._count("chat")
        answer = chat_answer(config.system_instruction, contents)
        first, _, remainder = answer.partition(" ")
        yield Result(text=first + " ", candidates=[], usage_metadata=None)
        yield Result(text=remainder, candidates=[Result(finish_reason="STOP")],
                     usage_metadata=Result(total_token_count=10))


synthetic_client = Result(models=SyntheticModels())
