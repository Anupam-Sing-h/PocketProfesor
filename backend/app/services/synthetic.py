"""Process-local synthetic SDK responses. Durable dispatch totals live in study_usage."""

import hashlib
import json
from collections import Counter
from threading import Lock
from types import SimpleNamespace as Result

from app.prompts.flashcard_prompt import FLASHCARD_SYSTEM_PROMPT
from app.prompts.quiz_prompt import QUIZ_SYSTEM_PROMPT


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
        if prompt == FLASHCARD_SYSTEM_PROMPT.format(count=12):
            self._count("flashcards")
            text = json.dumps({"flashcards": [
                {"front": f"Synthetic card {n}", "back": f"Sample answer {n}", "difficulty": "easy"}
                for n in range(1, 13)
            ]})
        elif prompt == QUIZ_SYSTEM_PROMPT.format(count=8):
            self._count("quiz")
            text = json.dumps({"questions": [
                {"question": f"Synthetic question {n}. Which number follows {n}?",
                 "options": [str(n + i) for i in range(4)], "correct_answer": str(n + 1),
                 "explanation": f"Add one to {n}."} for n in range(1, 9)
            ]})
        elif prompt and prompt.startswith("Create notes for the learner"):
            self._count("notes")
            passages = json.loads(kwargs["contents"])["passages"]
            text = json.dumps({"title": "Notes from the lesson", "sections": [
                {"heading": f"Passage {i + 1}", "points": [{"text": passage["excerpt"][:500],
                   "sources": [passage["source"]]}]} for i, passage in enumerate(passages[:6])
            ]})
        elif prompt and prompt.startswith("Create schedule for the learner"):
            self._count("schedule")
            context = json.loads(kwargs["contents"])
            passages = context["passages"]
            text = json.dumps({"title": "Lesson study plan", "sessions": [
                {"title": f"Review passage {i % len(passages) + 1}",
                 "task": {"text": "Read the passage and recall its main point.", "sources": [passages[i % len(passages)]["source"]]}}
                for i in range(context["preferences"]["session_count"])
            ]})
        elif prompt and prompt.startswith("Create mind-map for the learner"):
            self._count("mind-map")
            passages = json.loads(kwargs["contents"])["passages"]
            text = json.dumps({"title": "Lesson topic map",
                "root": {"text": passages[0]["excerpt"][:500], "sources": [passages[0]["source"]]},
                "branches": [{"label": f"Topic {i + 1}",
                    "explanation": {"text": passage["excerpt"][:500], "sources": [passage["source"]]},
                    "children": [{"label": "Source detail", "explanation": {
                        "text": passage["excerpt"][:500], "sources": [passage["source"]]}}]}
                    for i, passage in enumerate(passages[:4])]})
        elif prompt and prompt.startswith("Create knowledge-graph for the learner"):
            self._count("knowledge-graph")
            passages = json.loads(kwargs["contents"])["passages"]
            if len(passages) < 2:
                text = json.dumps({"insufficient_source": True})
            else:
                text = json.dumps({"title": "Lesson concept relationships", "concepts": [
                    {"id": f"concept-{i + 1}", "label": f"Concept {i + 1}",
                     "explanation": {"text": passage["excerpt"][:500], "sources": [passage["source"]]}}
                    for i, passage in enumerate(passages[:2])], "relationships": [
                        {"source": "concept-1", "target": "concept-2", "label": "is studied alongside",
                         "evidence": {"text": "Both concepts appear in the lesson.",
                                      "sources": [passage["source"] for passage in passages[:2]]}}
                    ]})
        elif prompt is None:
            self._count("translation")
            text = "Synthetic translation fixture."
        else:
            raise ValueError("Unsupported synthetic operation")
        return Result(text=text, usage_metadata=Result(total_token_count=17))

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

    def generate_content_stream(self, **kwargs):
        self._count("chat")
        yield Result(text="Synthetic ", candidates=[], usage_metadata=None)
        yield Result(text="chat reply.", candidates=[Result(finish_reason="STOP")],
                     usage_metadata=Result(total_token_count=10))


synthetic_client = Result(models=SyntheticModels())
