import datetime as dt

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Appointment

SLOT_TIMES = ["10:00", "11:00", "14:00", "15:00", "16:00"]


def available_slots(db: Session, preferred: dt.date | None = None, limit: int = 5) -> list[str]:
    booked = set(db.scalars(select(Appointment.slot_at).where(Appointment.status == "booked")))
    tomorrow = dt.date.today() + dt.timedelta(days=1)
    day = max(preferred or tomorrow, tomorrow)
    slots: list[str] = []

    for _ in range(14):
        if day.weekday() < 5:  # Mon-Fri only
            for t in SLOT_TIMES:
                slot = f"{day.isoformat()} {t}"
                if slot not in booked:
                    slots.append(slot)
                    if len(slots) == limit:
                        return slots
        day += dt.timedelta(days=1)
    return slots


def book_slot(db: Session, slot: str, call_id: int, customer_id: int | None) -> bool:
    """Backend re-validates the slot; never trusts the LLM. The DB UNIQUE constraint is the final guard."""
    try:
        when = dt.datetime.strptime(slot, "%Y-%m-%d %H:%M")
    except ValueError:
        return False

    if not (when.date() > dt.date.today() and when.weekday() < 5 and slot[-5:] in SLOT_TIMES):
        return False

    try:
        db.add(Appointment(call_id=call_id, customer_id=customer_id, slot_at=slot))
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False
