import json
import logging

from groq import Groq

from app.core.config import get_settings

logger = logging.getLogger(__name__)

INTENTS = [
    "greeting",
    "product_inquiry",
    "pricing_inquiry",
    "book_demo",
    "provide_info",
    "objection",
    "not_interested",
    "goodbye",
    "other",
]
SENTIMENTS = ["positive", "neutral", "negative"]


class LLMError(Exception):
    """Raised when the LLM call fails (message is safe to show users)."""

def _extra(model: str) -> dict:
    """gpt-oss models reason before answering; keep it low so replies fit the token limit."""
    return {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}

def _client() -> Groq:
    s = get_settings()
    if not s.groq_api_key:
        raise LLMError("Groq API key is not configured.")
    return Groq(api_key=s.groq_api_key)


def chat(messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Returns an assistant message dict; includes 'tool_calls' if the model requested tools."""
    s = get_settings()
    kwargs = {
        "model": s.groq_model,
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": 1000,  # short replies suit voice
    }
    kwargs.update(_extra(s.groq_model))
    
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    try:
        resp = _client().chat.completions.create(**kwargs)
    except LLMError:
        raise
    except Exception:
        logger.exception("Groq request failed")
        raise LLMError("The AI service is temporarily unavailable.")

    msg = resp.choices[0].message
    result = {"role": "assistant", "content": (msg.content or "").strip()}
    if msg.tool_calls:
        result["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in msg.tool_calls
        ]
    return result


def classify_turn(user_text: str, last_assistant_text: str = "") -> dict:
    """One cheap JSON-mode call for intent + sentiment. Never raises."""
    s = get_settings()
    fallback = {"intent": "other", "sentiment": "neutral"}
    system = (
        "Analyze the customer's latest message in a sales call. "
        f"Allowed intents: {', '.join(INTENTS)}. "
        f"Allowed sentiments: {', '.join(SENTIMENTS)}. "
        'Reply with JSON only, like {"intent": "product_inquiry", "sentiment": "neutral"}.'
    )
    user = f"Assistant said: {last_assistant_text}\nCustomer said: {user_text}"
    try:
        resp = _client().chat.completions.create(
            model=s.groq_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
            max_tokens=300,
            response_format={"type": "json_object"},
            **_extra(s.groq_model),
        )
        data = json.loads(resp.choices[0].message.content)
        return {
            "intent": data.get("intent") if data.get("intent") in INTENTS else "other",
            "sentiment": data.get("sentiment") if data.get("sentiment") in SENTIMENTS else "neutral",
        }
    except Exception:
        logger.warning("Turn classification failed", exc_info=True)
        return fallback


def summarize_call(transcript: str, profile: dict, demo_slot: str | None) -> dict:
    """Returns {summary, sentiment, next_step}, or {} if the call fails. Never raises."""
    s = get_settings()
    system = (
        "You write CRM call summaries for a sales team. Using only facts in the transcript, "
        'reply with JSON only: {"summary": "2-3 factual sentences", '
        '"sentiment": "positive|neutral|negative (customer overall)", '
        '"next_step": "one short recommended follow-up for the sales team"}.'
    )
    user = (
        f"Known details: {json.dumps(profile)}\n"
        f"Demo booked: {demo_slot or 'no'}\n\nTranscript:\n{transcript[-6000:]}"
    )
    try:
        resp = _client().chat.completions.create(
            model=s.groq_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.2,
            max_tokens=800,
            response_format={"type": "json_object"},
            **_extra(s.groq_model),
            
        )
        data = json.loads(resp.choices[0].message.content)
        return {
            "summary": str(data.get("summary") or "").strip(),
            "sentiment": data.get("sentiment") if data.get("sentiment") in SENTIMENTS else None,
            "next_step": str(data.get("next_step") or "").strip(),
        }
    except Exception:
        logger.warning("Call summarization failed", exc_info=True)
        return {}
