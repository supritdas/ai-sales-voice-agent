import json
import logging

from pydantic import ValidationError

from app.db.database import SessionLocal
from app.services import crm, rag
from app.tools import appointments
from app.tools.schemas import (
    BookDemoArgs,
    CheckAvailabilityArgs,
    SaveCustomerInfoArgs,
    SearchProductsArgs,
)

logger = logging.getLogger(__name__)


# ---- Tool handlers: (raw_args: dict, session: dict) -> dict ----

def _save_customer_info(raw: dict, session: dict) -> dict:
    args = SaveCustomerInfoArgs(**raw)
    updates = {k: v for k, v in args.model_dump().items() if v}
    session["profile"].update(updates)
    return {"saved_fields": list(updates), "profile": session["profile"]}


def _search_products(raw: dict, session: dict) -> dict:
    args = SearchProductsArgs(**raw)
    results = rag.search(args.query)
    if not results:
        return {
            "results": [],
            "note": "No matching information found. Tell the customer you don't have that "
            "detail and offer a demo with a specialist. Do not guess.",
        }
    return {
        "results": [{"source": r["source"], "text": r["text"]} for r in results],
        "instruction": "Answer using ONLY these results. If they don't cover the question, say so.",
    }


def _check_availability(raw: dict, session: dict) -> dict:
    args = CheckAvailabilityArgs(**raw)
    with SessionLocal() as db:
        return {"available_slots": appointments.available_slots(db, args.preferred_date)}


def _book_demo(raw: dict, session: dict) -> dict:
    args = BookDemoArgs(**raw)
    profile = session["profile"]

    if session["bookings"]:
        return {"error": "A demo is already booked for this customer."}
    missing = [f for f in ("name", "email") if not profile.get(f)]
    if missing:
        return {"error": f"Missing customer {', '.join(missing)}. Ask the customer first."}

    with SessionLocal() as db:
        call = crm.sync_profile(db, session)  # makes sure the customer row exists
        if not appointments.book_slot(db, args.slot, call.id, call.customer_id):
            return {"error": "Slot unavailable. Call check_availability and offer other slots."}

    session["bookings"].append(
        {"slot": args.slot, "name": profile["name"], "email": profile["email"]}
    )
    return {"booked": True, "slot": args.slot}


HANDLERS = {
    "save_customer_info": _save_customer_info,
    "search_products": _search_products,
    "check_availability": _check_availability,
    "book_demo": _book_demo,
}

# ---- Tool definitions sent to Groq ----

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "save_customer_info",
            "description": "Save customer details the customer has explicitly shared. Call whenever new details are given.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "company": {"type": "string"},
                    "need": {"type": "string", "description": "What the customer wants to achieve"},
                    "budget": {"type": "string"},
                    "timeline": {"type": "string", "description": "When they want to buy or start"},
                    "product_interest": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Look up product information, features, or pricing. Use before answering any product question.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Get open demo slots. Optionally start from a preferred date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "preferred_date": {"type": "string", "description": "YYYY-MM-DD"}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_demo",
            "description": "Book a demo. Only after the customer confirmed a specific slot and gave their name and email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "slot": {"type": "string", "description": "Format: YYYY-MM-DD HH:MM"}
                },
                "required": ["slot"],
            },
        },
    },
]


def execute_tool(name: str, raw_args: str, session: dict) -> dict:
    """Validate and run a tool the LLM requested. Always returns a dict."""
    handler = HANDLERS.get(name)
    if handler is None:
        return {"error": f"Unknown tool '{name}'."}

    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except ValueError:
        return {"error": "Arguments must be a JSON object."}

    try:
        return handler(args, session)
    except ValidationError as e:
        details = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
        return {"error": "Invalid arguments.", "details": details}
    except Exception:
        logger.exception("Tool '%s' failed", name)
        return {"error": "Tool failed internally."}
