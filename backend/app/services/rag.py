import logging
import re
import threading
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.core.config import get_settings

logger = logging.getLogger(__name__)

COLLECTION = "products"
MAX_CHUNK_CHARS = 800

_lock = threading.Lock()
_embedder: SentenceTransformer | None = None
_client: chromadb.ClientAPI | None = None


def _get_embedder() -> SentenceTransformer:
    global _embedder
    with _lock:
        if _embedder is None:
            _embedder = SentenceTransformer(get_settings().embedding_model)
        return _embedder


def _get_client() -> chromadb.ClientAPI:
    global _client
    with _lock:
        if _client is None:
            _client = chromadb.PersistentClient(
                path=get_settings().chroma_path,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        return _client


def _get_collection():
    return _get_client().get_or_create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}
    )


def _embed(texts: list[str]) -> list[list[float]]:
    return _get_embedder().encode(texts, normalize_embeddings=True).tolist()


# ---------- Loading and chunking ----------

def _split_long(text: str) -> list[str]:
    """Pack paragraphs into chunks of at most MAX_CHUNK_CHARS."""
    if len(text) <= MAX_CHUNK_CHARS:
        return [text]
    chunks, current = [], ""
    for para in re.split(r"\n\s*\n", text):
        if current and len(current) + len(para) > MAX_CHUNK_CHARS:
            chunks.append(current.strip())
            current = ""
        current += para + "\n\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks


def load_and_chunk(products_dir: str) -> list[dict]:
    """Split each markdown file into '## section' chunks, prefixed with the doc title."""
    chunks: list[dict] = []
    for path in sorted(Path(products_dir).glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title_match = re.match(r"#\s+(.+)", text)
        title = title_match.group(1).strip() if title_match else path.stem

        sections = re.split(r"^##\s+", text, flags=re.MULTILINE)[1:]
        for i, section in enumerate(sections):
            heading, _, body = section.partition("\n")
            body = body.strip()
            if not body:
                continue
            for j, piece in enumerate(_split_long(body)):
                chunks.append(
                    {
                        "id": f"{path.stem}-{i}-{j}",
                        "text": f"{title} - {heading.strip()}: {piece}",
                        "source": path.name,
                    }
                )
    return chunks


# ---------- Indexing and search ----------

def ingest() -> int:
    """Rebuild the index from scratch (removes stale chunks). Returns chunk count."""
    s = get_settings()
    chunks = load_and_chunk(s.products_dir)
    if not chunks:
        logger.warning("No product documents found in %s", s.products_dir)
        return 0

    client = _get_client()
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass  # collection did not exist yet
    collection = _get_collection()

    texts = [c["text"] for c in chunks]
    collection.add(
        ids=[c["id"] for c in chunks],
        documents=texts,
        embeddings=_embed(texts),
        metadatas=[{"source": c["source"]} for c in chunks],
    )
    logger.info("Indexed %d chunks", len(chunks))
    return len(chunks)


def ensure_index() -> None:
    """Index on first run only."""
    if _get_collection().count() == 0:
        ingest()


def search(query: str, top_k: int | None = None) -> list[dict]:
    """Returns relevant chunks only (filtered by distance threshold)."""
    s = get_settings()
    collection = _get_collection()
    if collection.count() == 0:
        return []

    res = collection.query(
        query_embeddings=_embed([query]),
        n_results=top_k or s.rag_top_k,
    )
    results = []
    for doc, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        if dist <= s.rag_max_distance:
            results.append({"text": doc, "source": meta["source"], "distance": round(dist, 3)})
    return results
