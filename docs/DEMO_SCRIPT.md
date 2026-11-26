# Interview demo script (about 5 minutes)

## Before the interview
- Start backend and frontend; confirm `/api/health` shows `groq_configured: true`.
- Do one test call first so the Whisper and embedding models are already loaded (the first turn is slow).
- Use Chrome/Edge, allow microphone, set the volume. Keep a headset on to avoid echo.
- Have `/docs` and the dashboard tab ready. Rehearse once.

## Flow
1. **Intro (30 s):** show the architecture diagram, one sentence per box. Stress: "the LLM requests tools, the backend validates and executes".
2. **Consent + call:** tick the consent box, start the call. Ava greets you.
3. **Say these (adapt naturally):**
   - "Hi, I'm looking for a CRM for my sales team of about 15 people."
   - "How much is the Growth plan?" -> grounded price from RAG ($39 per user per month).
   - "Do you integrate with Slack?" -> grounded answer.
   - "Does it work with Salesforce?" -> **not in the docs**, so Ava should admit she doesn't know and offer a demo. This shows hallucination control.
   - "My budget is about 600 dollars a month and we want to start this month."
   - "Sure, I'd like a demo. My name is <name>, email <email>, company <company>."
   - Pick one of the offered slots and confirm it.
4. **End call:** show the summary card.
5. **Dashboard:** open the new row. Point out score + breakdown chips, sentiment, demo slot, summary, next step, transcript, and the stats cards.
6. **Proof of safety (optional):** in `/docs`, show that `/api/admin/*` needs the key; mention the unique DB constraint preventing double booking; run `pytest -q`.
7. **Close (30 s):** what you would build next (telephony, calendar/CRM integration, streaming voice, auth) and the scaling plan from `docs/ARCHITECTURE.md`.

## If something fails
| Problem | Fallback |
|---|---|
| Mic or STT trouble | Explain the flow with the stored transcripts of an earlier call in the dashboard |
| Groq rate limit or outage | Show the error handling ("temporarily unavailable"), then show an earlier completed call |
| Slow first turn | Mention Whisper model loading; subsequent turns are faster |

## Likely questions
- *Why not let the LLM write to the DB?* Untrusted output; validation and business rules belong in code.
- *How do you stop hallucinations?* RAG with a distance threshold, a "use only these results" instruction, and a decline path. It reduces the problem but does not eliminate it.
- *How would it scale?* Section 5 of the architecture doc: stateless API, Redis sessions, Postgres, STT workers, queues.
- *Why rule-based scoring?* Explainable and testable; with real conversion data it could become a trained model.
- *Privacy?* Consent gate, audio never stored, retention purge, and a path to encryption and per-user auth.
