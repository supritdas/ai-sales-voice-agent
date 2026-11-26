# Architecture

## 1. Overview
```
Browser (React)                       FastAPI backend
 mic -> MediaRecorder  --audio-->  /api/voice/turn
 transcript, browser TTS  <--text--   |- Faster-Whisper (STT, local CPU)
 admin dashboard  --X-Admin-Key-->    |- Conversation manager (history + profile memory)
                                      |    '- Groq LLM (chat + tool calling + JSON classification)
                                      |- Tool executor (Pydantic-validated)
                                      |    |- search_products -> ChromaDB + Sentence Transformers
                                      |    |- save_customer_info
                                      |    '- check_availability / book_demo
                                      |- Scoring (rule-based) and call summary (LLM)
                                      '- SQLAlchemy -> SQLite (customers, calls, messages, appointments)
```

## 2. Request flow (one turn)
1. The browser records audio and posts it with the session id.
2. Whisper transcribes it.
3. One small Groq call classifies intent and sentiment.
4. The main Groq call runs with tool schemas, for up to 3 tool rounds. Tools run in the backend.
5. The reply is stored in SQLite, the profile is synced, and the reply is returned and spoken by the browser.
6. On End call (or idle timeout or tab close), the backend scores the lead, generates the summary, and finalizes the call.

## 3. Key design decisions
| Decision | Reason |
|---|---|
| Single agent + tools | Simplest design that covers the workflow; easy to debug |
| LLM only *requests* tools | Backend validates arguments (Pydantic), re-checks business rules, and writes to the DB. The UNIQUE constraint on `slot_at` stops double booking even under races |
| Profile memory separate from chat history | History is trimmed to the last 24 messages; key facts persist in `profile` and are re-injected into every prompt |
| Rule-based lead score | Transparent and explainable (breakdown stored per call); an LLM score would be unrepeatable |
| RAG with a distance threshold | Irrelevant queries return nothing, so the agent says "I don't have that detail" instead of guessing |
| Turn-based voice (push to talk) | Reliable and simple; streaming STT/TTS is a later optimization |
| Browser TTS | Zero cost and zero setup. Piper can replace it later without API changes |

## 4. Security
**Implemented in the MVP**
- Secrets only in `.env`, never in frontend code or git. The frontend never calls Groq directly.
- Pydantic validation on tool arguments and request bodies; SQLAlchemy parameterized queries.
- Explicit consent checkbox, enforced server-side (`/voice/start` rejects `consent: false`).
- Audio is processed in memory and **never stored**; only transcripts and extracted fields are kept.
- Admin API protected by a shared key (constant-time comparison). Without a key it is allowed only when `ENVIRONMENT=development`.
- Generic error messages to clients; details go to server logs only.
- Per-IP rate limiting, a cap on concurrent calls, an upload size limit, and a retention purge script.
- LLM output treated as untrusted: unknown tools, malformed JSON, and invalid arguments are rejected.

**Needed for production**
- **Authentication and authorization:** replace the shared key with admin login (OAuth/JWT) and roles (admin, sales rep). Per-user access to leads.
- **Encryption:** HTTPS/TLS everywhere; encrypt the database at rest (managed Postgres encryption or disk encryption); keep secrets in a secrets manager.
- **Data retention and privacy:** define retention per jurisdiction, support deletion requests, and store a consent record with timestamp and wording. Call-recording and AI-disclosure laws vary by country, so legal review is required before real customers.
- **Prompt injection:** customers can say anything to the agent. The tool-validation design limits the damage, since the agent cannot read other customers' data or write arbitrary SQL.
- **Other:** restricted CORS origins, security headers, dependency scanning, audit log for admin actions.

## 5. Scalability to 100,000 registered users
**Terminology**
- *Registered users:* rows in the database (storage cost only).
- *Active users:* people who use the system in a period (for example daily).
- *Concurrent voice calls:* calls in progress at the same moment. This is the real capacity limit, because each call consumes STT, LLM, and connection resources.

**Illustrative sizing (assumptions, not measurements):** 100,000 registered, 5% active daily = 5,000 calls/day at about 4 minutes each = 20,000 call-minutes/day. Concentrated in 8 busy hours, that averages about 42 concurrent calls, and a 3x peak is about 125 concurrent calls.

**Architecture changes**
| MVP | At scale |
|---|---|
| One Uvicorn process | Several stateless FastAPI instances behind a load balancer |
| SQLite | PostgreSQL (managed, with read replicas and migrations via Alembic) |
| In-memory sessions and rate limits | Redis for sessions, caching, and shared rate limiting |
| Whisper in the API process | Separate STT worker pool (GPU or faster-whisper on dedicated nodes) fed by a queue |
| Summaries run inline on call end | Background workers via a queue (Celery/RQ/Redis Streams); retry on failure |
| Local ChromaDB | Chroma server, Qdrant, or pgvector |
| Audio not stored | If recordings are needed: object storage (S3-compatible) with lifecycle rules |
| Turn-based HTTP | WebSocket/WebRTC streaming with streaming STT and TTS to cut latency |
| Free-tier Groq | Paid plan or a self-hosted open model; handle 429s with retries, backoff, and a fallback model |
| Logs to console | Structured logs, metrics (Prometheus/Grafana), tracing, alerting, and per-tenant rate limits |

Fault tolerance: health checks, graceful degradation (if the LLM is down, say so and offer a callback), idempotent booking (already enforced by the DB constraint), and circuit breakers around Groq.

## 6. Deployment
- **MVP/demo:** run locally, or one small VM with Docker Compose (backend, frontend static build behind Nginx/Caddy for HTTPS). Whisper `base` on CPU needs a few GB of RAM.
- **Config:** every environment-specific value is an environment variable (`ENVIRONMENT=production`, `ADMIN_API_KEY`, `FRONTEND_ORIGIN`, `DATABASE_URL`).
- **Production:** containers on Kubernetes or a managed container service, managed Postgres and Redis, CI/CD running `pytest`, and secrets from a secrets manager.

## 7. Commercial feasibility
- **Value:** automates first-contact qualification and demo scheduling, which are repetitive and time-sensitive. Reps get a scored lead, summary, and next step.
- **Likely customers:** SMB SaaS, education/admissions, real estate, and clinics (with stricter compliance).
- **Cost drivers:** LLM tokens, STT compute, and telephony if phone calls are added. The MVP uses free or local components, but free LLM tiers have rate limits and policies that can change, so verify current terms before relying on them.
- **Revenue model options:** per-seat SaaS, per-qualified-lead, or usage-based pricing per call minute.
- **Gaps before selling:** telephony integration (SIP/Twilio-style), calendar and CRM integrations (Google Calendar, HubSpot, Salesforce), multi-tenancy, multilingual support, evaluation of answer accuracy, and compliance.
- **Risks:** speech recognition errors on accents and noise, hallucination (mitigated by RAG grounding and tool validation, not eliminated), latency, and legal rules on AI voice calls.

## 8. Known MVP limitations
- Live session state is in memory: a restart interrupts active calls (they are marked "abandoned").
- Single-instance rate limiting and sessions.
- Shared admin key instead of user accounts; SQLite file is not encrypted.
- Whisper on CPU adds a delay of a few seconds per turn; browser TTS quality varies.
- The product knowledge base is fictional sample data.
- Lead scoring weights are hand-picked, not learned from outcomes.
