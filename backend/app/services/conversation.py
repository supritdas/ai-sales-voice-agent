import datetime as dt
import json
import logging
import time
import uuid

from app.db.database import SessionLocal
from app.services import crm, llm
from app.tools.registry import TOOL_SCHEMAS, execute_tool

logger = logging.getLogger(__name__)

BASE_PROMPT = (
    "You are Ava, a friendly AI sales assistant on a phone call. "
    "Speak in short, natural sentences (1-3 sentences). No lists, no markdown, no emojis. "
    "Ask one question at a time to understand the customer's needs.\n"
    "Rules:\n"
    "- For any product, feature or pricing question, call search_products first, "
    "then answer using only what it returns. If it returns nothing relevant, say you "
    "don't have that detail and offer a demo with a specialist. "
    "Never invent product details, prices, or availability.\n"
    "- When the customer shares personal or requirement details, call save_customer_info.\n"
    "- If the customer seems interested, offer a demo. Call check_availability before "
    "suggesting times, and offer at most 2-3 slots in a natural spoken format.\n"
    "- Collect the customer's name and email before booking. Call book_demo only after "
    "the customer confirms one specific slot.\n"
    "- Only say a demo is booked if book_demo returned booked=true."
)

GREETING = (
    "Hello, this is Ava, an AI sales assistant. "
    "I can help you find the right product and book a demo. How can I help you today?"
)

FALLBACK_REPLY = "Sorry, I didn't catch that. Could you say it again?"
MAX_MESSAGES = 24
MAX_TOOL_ROUNDS = 3

# Live conversation state (in memory). Durable data lives in SQLite via crm.py.
_sessions: dict[str, dict] = {}


def start_session() -> tuple[str, str]:
    session_id = uuid.uuid4().hex
    with SessionLocal() as db:
        crm.create_call(db, session_id)
        crm.log_messages(db, session_id, [("assistant", GREETING)])

    _sessions[session_id] = {
        "id": session_id,
        "messages": [{"role": "assistant", "content": GREETING}],
        "profile": {},  # long-term memory: facts about the customer
        "intent": None,
        "intents": [],
        "sentiments": [],
        "bookings": [],
        "last_active": time.time(),
    }
    return session_id, GREETING


def session_exists(session_id: str) -> bool:
    return session_id in _sessions


def get_session_state(session_id: str) -> dict:
    s = _sessions[session_id]
    return {
        "intent": s["intent"],
        "sentiments": s["sentiments"],
        "profile": s["profile"],
        "bookings": s["bookings"],
        "message_count": len(s["messages"]),
    }


def _system_prompt(session: dict) -> str:
    profile = session["profile"]
    known = ", ".join(f"{k}: {v}" for k, v in profile.items()) or "nothing yet"
    return (
        f"{BASE_PROMPT}\n\n"
        f"Today's date: {dt.date.today().isoformat()}.\n"
        f"Known customer details: {known}.\n"
        f"Customer's current intent: {session['intent']}."
    )


def _last_assistant_text(session: dict) -> str:
    for m in reversed(session["messages"]):
        if m["role"] == "assistant" and m.get("content"):
            return m["content"]
    return ""


def _trim(session: dict) -> None:
    """Keep recent messages; the profile preserves key facts. Start on a user turn
    so tool-call/tool-result pairs are never split."""
    msgs = session["messages"]
    if len(msgs) > MAX_MESSAGES:
        msgs = msgs[-MAX_MESSAGES:]
        while msgs and msgs[0]["role"] != "user":
            msgs.pop(0)
        session["messages"] = msgs


def _run_agent(session: dict) -> str:
    for _ in range(MAX_TOOL_ROUNDS):
        prompt = [{"role": "system", "content": _system_prompt(session)}] + session["messages"]
        out = llm.chat(prompt, tools=TOOL_SCHEMAS)
        session["messages"].append(out)

        if not out.get("tool_calls"):
            return out["content"] or FALLBACK_REPLY

        for call in out["tool_calls"]:
            result = execute_tool(call["function"]["name"], call["function"]["arguments"], session)
            session["messages"].append(
                {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)}
            )

    # Tool round limit reached: force a plain spoken answer
    prompt = [{"role": "system", "content": _system_prompt(session)}] + session["messages"]
    out = llm.chat(prompt, tools=None)
    session["messages"].append({"role": "assistant", "content": out["content"]})
    return out["content"] or FALLBACK_REPLY


def _persist_turn(session: dict, user_text: str, reply: str) -> None:
    """Persistence problems are logged but must not break the live call."""
    try:
        with SessionLocal() as db:
            crm.log_messages(db, session["id"], [("user", user_text), ("assistant", reply)])
            crm.sync_profile(db, session)
    except Exception:
        logger.exception("Failed to persist turn")


def respond(session_id: str, user_text: str) -> str:
    session = _sessions[session_id]
    session["last_active"] = time.time()
    turn = llm.classify_turn(user_text, _last_assistant_text(session))
    session["intent"] = turn["intent"]

    checkpoint = len(session["messages"])
    session["messages"].append({"role": "user", "content": user_text})

    try:
        reply = _run_agent(session)
    except llm.LLMError:
        del session["messages"][checkpoint:]  # roll back the failed turn
        raise

    session["intents"].append(turn["intent"])
    session["sentiments"].append(turn["sentiment"])
    _trim(session)
    _persist_turn(session, user_text, reply)
    return reply


def end_session(session_id: str) -> dict | None:
    """Score the lead, summarize, save, and free memory. Safe to call twice."""
    session = _sessions.get(session_id)
    with SessionLocal() as db:
        if session is None:  # already ended (or unknown)
            call = crm.get_call(db, session_id)
            return crm.call_to_dict(db, call) if call else None

        call = crm.finalize_call(db, session)
        result = crm.call_to_dict(db, call)

    _sessions.pop(session_id, None)
    return result


def active_count() -> int:
    return len(_sessions)


def sweep_idle(max_idle_seconds: int) -> int:
    """Finalize calls whose user went away without clicking End call."""
    now = time.time()
    stale = [sid for sid, s in list(_sessions.items()) if now - s["last_active"] > max_idle_seconds]
    for sid in stale:
        try:
            end_session(sid)
        except Exception:
            logger.exception("Failed to finalize idle session")
            _sessions.pop(sid, None)
    return len(stale)
