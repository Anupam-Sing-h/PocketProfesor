from fastapi import APIRouter, Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.access import protect
from app.config import settings
from app.database import database_ready
from app.errors import handle_http_error, handle_validation_error
from app.limits import RequestBoundary, StagingBoundary
from app.routers import chat, content, flashcards, quiz, study_materials, study_progress
from app.usage import meter_ready

app = FastAPI(title="PocketProfesor API", version="1.0.0")

app.add_exception_handler(HTTPException, handle_http_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_middleware(RequestBoundary)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    expose_headers=["Retry-After", "X-Usage-Warning", "X-Usage-Reset"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if settings.synthetic:
    app.add_middleware(StagingBoundary)

private = APIRouter(dependencies=[Depends(protect)])
private.include_router(content.router, tags=["Content"])
private.include_router(flashcards.router, tags=["Flashcards"])
private.include_router(quiz.router, tags=["Quiz"])
private.include_router(chat.router, tags=["Chat"])
private.include_router(study_progress.router, tags=["Study Progress"])
private.include_router(study_materials.router, tags=["Study Materials"])

app.include_router(private)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}


@app.get("/ready", responses={503: {"description": "A required service is unconfigured or unavailable"}})
async def readiness_check(meter: bool = Depends(meter_ready)):
    if not (meter and (settings.synthetic or settings.gemini_api_key) and await database_ready()):
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}
