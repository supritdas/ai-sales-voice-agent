import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.core.config import get_settings
from app.core.ratelimit import rate_limit
from app.schemas.voice import EndRequest, EndResponse, StartRequest, StartResponse, TurnResponse
from app.services import conversation, llm, stt

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"], dependencies=[Depends(rate_limit)])


@router.post("/start", response_model=StartResponse)
def start(body: StartRequest):
    if not body.consent:
        raise HTTPException(status_code=400, detail="Consent is required to start a call.")
    if conversation.active_count() >= get_settings().max_active_sessions:
        raise HTTPException(status_code=503, detail="All lines are busy. Please try again shortly.")
    session_id, greeting = conversation.start_session()
    return StartResponse(session_id=session_id, greeting=greeting)


# Sync endpoint: FastAPI runs it in a thread pool, so Whisper won't block the server
@router.post("/turn", response_model=TurnResponse)
def turn(session_id: str = Form(...), audio: UploadFile = File(...)):
    if not conversation.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Unknown session. Please restart the call.")

    data = audio.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio.")
    if len(data) > get_settings().max_audio_bytes:
        raise HTTPException(status_code=413, detail="Audio too large.")

    try:
        text = stt.transcribe(data)
    except Exception:
        logger.exception("Transcription failed")
        raise HTTPException(status_code=422, detail="Could not process the audio.")

    if not text:
        raise HTTPException(status_code=422, detail="I couldn't hear anything. Please try again.")

    try:
        reply = conversation.respond(session_id, text)
    except llm.LLMError as e:
        raise HTTPException(status_code=503, detail=str(e))

    return TurnResponse(transcript=text, reply=reply)


@router.post("/end", response_model=EndResponse)
def end(body: EndRequest):
    result = conversation.end_session(body.session_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown session.")
    return result


# Dev-only helper to inspect memory, intent and bookings while testing
@router.get("/session/{session_id}")
def session_state(session_id: str):
    if get_settings().environment != "development":
        raise HTTPException(status_code=404, detail="Not found.")
    if not conversation.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Unknown session.")
    return conversation.get_session_state(session_id)
