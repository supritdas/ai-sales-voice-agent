import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin as admin_api
from app.api import health, voice
from app.api import rag as rag_api
from app.core.config import get_settings
from app.db import models  # noqa: F401  (registers tables)
from app.db.database import Base, SessionLocal, engine
from app.services import conversation, crm, rag

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
settings = get_settings()


async def _idle_sweeper():
    while True:
        await asyncio.sleep(60)
        try:
            # finalize_call makes a Groq request, so keep it off the event loop
            await asyncio.to_thread(conversation.sweep_idle, settings.session_idle_seconds)
        except Exception:
            logger.exception("Idle sweep failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        closed = crm.close_orphaned_calls(db)
        if closed:
            logger.info("Marked %d interrupted calls as abandoned", closed)
    try:
        rag.ensure_index()
    except Exception:
        logger.exception("RAG indexing failed; product search will return no results")

    sweeper = asyncio.create_task(_idle_sweeper())
    yield
    sweeper.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


app.include_router(health.router, prefix="/api")
app.include_router(voice.router, prefix="/api")
app.include_router(rag_api.router, prefix="/api")
app.include_router(admin_api.router, prefix="/api")


@app.get("/")
def root():
    return {"message": f"{settings.app_name} backend is running"}
