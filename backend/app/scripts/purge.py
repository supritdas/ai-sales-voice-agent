import datetime as dt
import logging

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.database import SessionLocal
from app.db.models import Appointment, Call, CallMessage, Customer

logging.basicConfig(level=logging.INFO)


def purge() -> int:
    """Delete finished calls (and their transcripts/appointments) older than RETENTION_DAYS,
    then customers who no longer have any call."""
    days = get_settings().retention_days
    cutoff = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(days=days)

    with SessionLocal() as db:
        old_ids = select(Call.id).where(Call.started_at < cutoff, Call.status != "active")
        db.execute(delete(CallMessage).where(CallMessage.call_id.in_(old_ids)))
        db.execute(delete(Appointment).where(Appointment.call_id.in_(old_ids)))
        removed = db.execute(delete(Call).where(Call.id.in_(old_ids))).rowcount

        still_used = select(Call.customer_id).where(Call.customer_id.isnot(None))
        db.execute(delete(Customer).where(Customer.id.not_in(still_used)))
        db.commit()
    return removed


if __name__ == "__main__":
    print(f"Purged {purge()} calls older than {get_settings().retention_days} days.")
