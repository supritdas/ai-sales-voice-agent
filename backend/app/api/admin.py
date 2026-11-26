import datetime as dt
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import Appointment, Call, CallMessage, Customer
from app.services import crm


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    """MVP auth: shared admin key header. Without a key set, only development is allowed."""
    s = get_settings()
    if s.admin_api_key:
        supplied = (x_admin_key or "").encode()
        if not secrets.compare_digest(supplied, s.admin_api_key.encode()):
            raise HTTPException(status_code=401, detail="Invalid admin key.")
    elif s.environment != "development":
        raise HTTPException(status_code=403, detail="Admin access is not configured.")


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(Call.id))) or 0
    completed_q = Call.status == "completed"
    completed = db.scalar(select(func.count(Call.id)).where(completed_q)) or 0
    avg_score = db.scalar(select(func.avg(Call.lead_score)).where(completed_q)) or 0

    labels = dict(
        db.execute(
            select(Call.lead_label, func.count()).where(completed_q).group_by(Call.lead_label)
        ).all()
    )
    sentiments = dict(
        db.execute(
            select(Call.sentiment, func.count()).where(completed_q).group_by(Call.sentiment)
        ).all()
    )

    appointments = db.scalar(
        select(func.count(Appointment.id)).where(Appointment.status == "booked")
    ) or 0
    calls_with_demo = db.scalar(select(func.count(func.distinct(Appointment.call_id)))) or 0

    # Calls per day, last 7 days (timestamps are stored as UTC)
    today = dt.datetime.now(dt.timezone.utc).date()
    days = [today - dt.timedelta(days=i) for i in range(6, -1, -1)]
    since = dt.datetime.combine(days[0], dt.time.min)
    started = db.scalars(select(Call.started_at).where(Call.started_at >= since)).all()
    per_day = {d.isoformat(): 0 for d in days}
    for ts in started:
        key = ts.date().isoformat()
        if key in per_day:
            per_day[key] += 1

    return {
        "total_calls": total,
        "completed_calls": completed,
        "avg_lead_score": round(float(avg_score), 1),
        "demo_conversion_pct": round(100 * calls_with_demo / completed, 1) if completed else 0,
        "appointments": appointments,
        "labels": {k: labels.get(k, 0) for k in ("hot", "warm", "cold")},
        "sentiments": {k: sentiments.get(k, 0) for k in ("positive", "neutral", "negative")},
        "calls_per_day": [{"date": d, "count": c} for d, c in per_day.items()],
    }


@router.get("/calls")
def list_calls(
    label: str | None = Query(default=None, pattern="^(hot|warm|cold)$"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = select(Call).order_by(Call.id.desc()).limit(limit)
    if label:
        query = query.where(Call.lead_label == label)
    return [crm.call_to_dict(db, c) for c in db.scalars(query)]


@router.get("/calls/{call_id}")
def call_detail(call_id: int, db: Session = Depends(get_db)):
    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found.")
    data = crm.call_to_dict(db, call)
    rows = db.scalars(
        select(CallMessage).where(CallMessage.call_id == call_id).order_by(CallMessage.id)
    )
    data["messages"] = [{"role": r.role, "text": r.text} for r in rows]
    return data


@router.get("/appointments")
def list_appointments(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Appointment, Customer)
        .join(Customer, Appointment.customer_id == Customer.id, isouter=True)
        .order_by(Appointment.slot_at)
        .limit(100)
    ).all()
    return [
        {
            "id": a.id,
            "call_id": a.call_id,
            "slot": a.slot_at,
            "status": a.status,
            "name": c.name if c else None,
            "email": c.email if c else None,
            "company": c.company if c else None,
        }
        for a, c in rows
    ]
