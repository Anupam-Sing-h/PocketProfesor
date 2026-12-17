from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.config import settings
from app.database import database_ready
from app.errors import handle_http_error, handle_validation_error
from app.limits import RequestBoundary
from app.routers import chat, content, flashcards, quiz, study_progress

app = FastAPI(title="PocketProfesor API", version="1.0.0")

app.add_exception_handler(HTTPException, handle_http_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_middleware(RequestBoundary)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(content.router, tags=["Content"])
app.include_router(flashcards.router, tags=["Flashcards"])
app.include_router(quiz.router, tags=["Quiz"])
app.include_router(chat.router, tags=["Chat"])
app.include_router(study_progress.router, tags=["Study Progress"])

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}


@app.get("/ready", responses={503: {"description": "A required service is unconfigured or unavailable"}})
async def readiness_check():
    if not (settings.gemini_api_key and await database_ready()):
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}
