import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import models  # noqa: F401
from app.db.database import Base
from app.services.scoring import score_lead
from app.tools import appointments
from app.tools.registry import execute_tool


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def next_weekday(min_days_ahead: int = 2) -> dt.date:
    day = dt.date.today() + dt.timedelta(days=min_days_ahead)
    while day.weekday() >= 5:
        day += dt.timedelta(days=1)
    return day


# ---- scoring ----

def test_full_lead_scores_100_hot():
    profile = {
        "name": "Sam", "email": "sam@example.com", "phone": "+911234567890",
        "company": "Acme", "need": "CRM", "budget": "$500", "product_interest": "Nimbus CRM",
        "timeline": "this month",
    }
    score, label, _ = score_lead(profile, demo_booked=True, last_intent="book_demo")
    assert (score, label) == (100, "hot")


def test_empty_lead_is_cold():
    assert score_lead({}, False, None)[:2] == (0, "cold")


def test_not_interested_is_capped():
    profile = {"name": "A", "email": "a@b.co", "need": "x", "budget": "y"}
    score, label, _ = score_lead(profile, False, "not_interested")
    assert score == 30 and label == "cold"


# ---- tool validation (LLM output is untrusted) ----

def test_unknown_tool():
    assert "error" in execute_tool("drop_tables", "{}", {})


def test_bad_json_arguments():
    assert "error" in execute_tool("save_customer_info", "not json", {"profile": {}})


def test_invalid_email_rejected():
    session = {"profile": {}}
    result = execute_tool("save_customer_info", '{"email": "nope"}', session)
    assert result["error"] == "Invalid arguments."
    assert session["profile"] == {}


def test_valid_info_saved():
    session = {"profile": {}}
    execute_tool("save_customer_info", '{"name": "Sam", "email": "sam@example.com"}', session)
    assert session["profile"] == {"name": "Sam", "email": "sam@example.com"}


def test_booking_requires_name_and_email():
    session = {"profile": {}, "bookings": []}
    slot = f"{next_weekday()} 10:00"
    result = execute_tool("book_demo", f'{{"slot": "{slot}"}}', session)
    assert "Missing customer" in result["error"]


# ---- appointments ----

def test_double_booking_blocked(db):
    slot = f"{next_weekday()} 10:00"
    assert appointments.book_slot(db, slot, call_id=1, customer_id=None)
    assert not appointments.book_slot(db, slot, call_id=2, customer_id=None)
    assert slot not in appointments.available_slots(db, limit=20)


def test_invalid_slots_rejected(db):
    weekday = next_weekday()
    saturday = weekday + dt.timedelta(days=(5 - weekday.weekday()) % 7 or 7)
    bad = [
        f"{dt.date.today()} 10:00",       # not in the future
        f"{saturday} 10:00",              # weekend
        f"{weekday} 03:00",               # not an offered time
        "tomorrow morning",               # bad format
    ]
    for slot in bad:
        assert not appointments.book_slot(db, slot, call_id=1, customer_id=None)
