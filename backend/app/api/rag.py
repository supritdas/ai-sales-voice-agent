from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.services import rag

router = APIRouter(prefix="/rag", tags=["rag"])


# Dev-only: test retrieval and tune RAG_MAX_DISTANCE without using voice
@router.get("/search")
def search(q: str = Query(min_length=2, max_length=200)):
    if get_settings().environment != "development":
        raise HTTPException(status_code=404, detail="Not found.")
    return {"query": q, "results": rag.search(q)}
