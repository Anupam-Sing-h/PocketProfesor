from datetime import datetime
from typing import Annotated, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

# ─── Content ───

class ProcessVideoRequest(BaseModel):
    url: str


class ProcessVideoWithTranscriptRequest(BaseModel):
    url: str
    title: str
    transcript_text: str
    thumbnail_url: Optional[str] = None
    duration: Optional[str] = None
    language_code: str = "en"


class ProcessVideoResponse(BaseModel):
    content_id: str
    title: str
    status: str


class ContentSummaryResponse(BaseModel):
    id: str
    title: str
    source_type: str
    status: str
    thumbnail_url: Optional[str] = None
    page_count: Optional[int] = None
    duration: Optional[str] = None
    created_at: datetime


class ContentResponse(ContentSummaryResponse):
    source_url: Optional[str] = None
    raw_text: str


class ContentListResponse(BaseModel):
    contents: List[ContentResponse]


class ContentSummaryListResponse(BaseModel):
    contents: List[ContentSummaryResponse]


class ContentPageCursor(BaseModel):
    created_at: datetime
    id: UUID


class ContentSummaryPageResponse(ContentSummaryListResponse):
    next_cursor: ContentPageCursor | None


class ContentPassageResponse(BaseModel):
    text: str
    page: int | None


# ─── Flashcards ───

class GenerateRequest(BaseModel):
    content_id: str
    request_id: UUID


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class GeneratedCard(BaseModel):
    front: Text
    back: Text
    difficulty: Literal["easy", "medium", "hard"]


class GeneratedDeck(BaseModel):
    flashcards: list[GeneratedCard] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_fronts(self):
        if len({" ".join(card.front.casefold().split()) for card in self.flashcards}) != len(self.flashcards):
            raise ValueError("Repeated flashcard prompt")
        return self


class GeneratedQuestion(BaseModel):
    question: Text
    options: list[Text] = Field(min_length=4, max_length=4)
    correct_answer: Text
    explanation: Text

    @model_validator(mode="after")
    def validate_options(self):
        if len({" ".join(o.casefold().split()) for o in self.options}) != 4 or self.correct_answer not in self.options:
            raise ValueError("Expected four distinct options and a matching answer")
        return self


class GeneratedQuiz(BaseModel):
    questions: list[GeneratedQuestion] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_questions(self):
        if len({" ".join(q.question.casefold().split()) for q in self.questions}) != len(self.questions):
            raise ValueError("Repeated question")
        return self


class FlashcardResponse(BaseModel):
    id: int
    stable_card_id: int
    front: str
    back: str
    difficulty: str
    order_index: int


class FlashcardSetResponse(BaseModel):
    version_id: UUID
    flashcards: List[FlashcardResponse]
    content_id: str


# ─── Quiz ───

class QuizQuestionResponse(BaseModel):
    id: int
    question: str
    options: List[str]


class QuizSummary(BaseModel):
    score: int
    total: int
    percentage: float


class QuizResponse(BaseModel):
    version_id: UUID
    latest_result: QuizSummary | None = None
    questions: List[QuizQuestionResponse]
    content_id: str


class QuizAnswerRequest(BaseModel):
    version_id: UUID
    request_id: UUID
    content_id: str
    answers: Dict[int, str]


class QuizResultItem(BaseModel):
    question_id: int
    correct: bool
    selected_answer: str
    correct_answer: str
    explanation: str


class QuizEvaluationResponse(QuizSummary):
    results: List[QuizResultItem]


# ─── Chat ───

class ChatRequest(BaseModel):
    request_id: UUID
    content_id: str
    message: str
    session_id: str


class ChatMessageResponse(BaseModel):
    id: str
    role: str
    message: str
    sources: List[str] = Field(default_factory=list)
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    messages: List[ChatMessageResponse]


# ─── Errors ───

class ErrorResponse(BaseModel):
    detail: str
    error_code: str
