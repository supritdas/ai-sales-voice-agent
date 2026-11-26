# AI Sales Voice Agent (MVP)

A voice sales assistant ("Ava") that talks to a customer, answers product questions from a knowledge
base (RAG), qualifies the lead, analyzes sentiment, books a demo, and shows everything on an admin dashboard.

Stack: React + Vite + Tailwind | FastAPI | Groq LLM | Faster-Whisper (STT) | browser SpeechSynthesis (TTS)
| ChromaDB + Sentence Transformers | SQLite + SQLAlchemy.

## Setup
```bash
# Backend (Python 3.10+)
cd backend
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # Windows: copy .env.example .env ; then add GROQ_API_KEY
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal, Node 18+)
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 in Chrome or Edge. API docs: http://localhost:8000/docs


## Useful commands
```bash
cd backend
python -m app.scripts.ingest     # rebuild the product index after editing data/products/
python -m app.scripts.purge      # delete data older than RETENTION_DAYS
pytest -q                        # unit tests (no API key needed)
```

## Documentation
- `docs/ARCHITECTURE.md`: design, security, scaling, deployment, commercial feasibility
- `docs/DEMO_SCRIPT.md`: interview demo walkthrough
