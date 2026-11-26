import datetime as dt
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Appointment, Call, CallMessage, Customer
from app.services import llm, scoring

logger = logging.getLogger(__name__)


def create_call(db: Session, session_id: str) -> Call:
    call = Call(session_id=session_id, consent_given=True)
    db.add(call)
    db.commit()
    return call


def get_call(db: Session, session_id: str) -> Call | None:
    return db.scalar(select(Call).where(Call.session_id == session_id))


def log_messages(db: Session, session_id: str, items: list[tuple[str, str]]) -> None:
    call = get_call(db, session_id)
    for role, text in items:
        db.add(CallMessage(call_id=call.id, role=role, text=text))
    db.commit()


def _link_customer(db: Session, call: Call, profile: dict) -> None:
    fields = {k: profile[k] for k in ("name", "email", "phone", "company") if profile.get(k)}
    if not fields:
        return
    if "email" in fields:
        fields["email"] = fields["email"].lower()

    customer = None
    if "email" in fields:
        customer = db.scalar(select(Customer).where(Customer.email == fields["email"]))
    if customer is None and call.customer_id:
        customer = db.get(Customer, call.customer_id)
    if customer is None:
        customer = Customer()
        db.add(customer)

    for key, value in fields.items():
        setattr(customer, key, value)
    db.flush()
    call.customer_id = customer.id


def sync_profile(db: Session, session: dict) -> Call:
    """Copy the in-memory profile and intent into the CRM tables."""
    call = get_call(db, session["id"])
    profile = session["profile"]
    for field in ("need", "budget", "timeline", "product_interest"):
        if profile.get(field):
            setattr(call, field, profile[field])
    call.intent = session["intent"]
    _link_customer(db, call, profile)
    db.commit()
    return call


def _transcript(db: Session, call: Call) -> str:
    rows = db.scalars(
        select(CallMessage).where(CallMessage.call_id == call.id).order_by(CallMessage.id)
    )
    return "\n".join(f"{'Customer' if r.role == 'user' else 'Ava'}: {r.text}" for r in rows)


def _majority(values: list[str]) -> str:
    return max(set(values), key=values.count) if values else "neutral"


def _fallback_summary(profile: dict, slot: str | None) -> str:
    who = profile.get("name") or "The customer"
    topic = profile.get("need") or profile.get("product_interest") or "our products"
    demo = f"A demo was booked for {slot}." if slot else "No demo was booked."
    return f"{who} enquired about {topic}. {demo}"


def finalize_call(db: Session, session: dict) -> Call:
    call = sync_profile(db, session)
    if call.status == "completed":
        return call

    profile = session["profile"]
    slot = session["bookings"][0]["slot"] if session["bookings"] else None
    intents = [i for i in session["intents"] if i not in ("goodbye", "other")]

    score, label, breakdown = scoring.score_lead(
        profile, demo_booked=bool(slot), last_intent=intents[-1] if intents else None
    )

    if not session["sentiments"]:  # customer never spoke
        summary, sentiment, next_step = "The call ended without any customer conversation.", "neutral", None
    else:
        result = llm.summarize_call(_transcript(db, call), profile, slot)
        summary = result.get("summary") or _fallback_summary(profile, slot)
        sentiment = result.get("sentiment") or _majority(session["sentiments"])
        next_step = result.get("next_step") or None

    call.lead_score = score
    call.lead_label = label
    call.score_breakdown = json.dumps(breakdown)
    call.sentiment = sentiment
    call.summary = summary
    call.next_step = next_step
    call.status = "completed"
    call.ended_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    return call


def call_to_dict(db: Session, call: Call) -> dict:
    customer = db.get(Customer, call.customer_id) if call.customer_id else None
    appt = db.scalar(select(Appointment).where(Appointment.call_id == call.id))
    return {
        "call_id": call.id,
        "session_id": call.session_id,
        "status": call.status,
        "started_at": call.started_at.isoformat(),
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "customer": (
            {"name": customer.name, "email": customer.email,
             "phone": customer.phone, "company": customer.company}
            if customer else None
        ),
        "intent": call.intent,
        "need": call.need,
        "budget": call.budget,
        "timeline": call.timeline,
        "product_interest": call.product_interest,
        "lead_score": call.lead_score,
        "lead_label": call.lead_label,
        "score_breakdown": json.loads(call.score_breakdown) if call.score_breakdown else {},
        "sentiment": call.sentiment,
        "summary": call.summary,
        "next_step": call.next_step,
        "appointment": appt.slot_at if appt else None,
    }


def close_orphaned_calls(db: Session) -> int:
    """Calls still 'active' at startup lost their in-memory state (server restart)."""
    rows = db.scalars(select(Call).where(Call.status == "active")).all()
    for call in rows:
        call.status = "abandoned"
        call.ended_at = dt.datetime.now(dt.timezone.utc)
        call.summary = call.summary or "Call was interrupted before it could be summarized."
    db.commit()
    return len(rows)
