import re

# Weights add up to 100
WEIGHTS = {
    "email": 10,
    "phone": 5,
    "name": 5,
    "company": 5,
    "need": 15,
    "budget": 15,
    "product_interest": 5,
    "timeline": 10,
    "urgent_timeline": 5,
    "demo_booked": 25,
}

URGENT = re.compile(
    r"\b(asap|urgent|immediately|right away|this week|next week|this month|now|soon)\b",
    re.IGNORECASE,
)


def score_lead(profile: dict, demo_booked: bool, last_intent: str | None) -> tuple[int, str, dict]:
    """Transparent rule-based score (0-100). Returns (score, label, breakdown)."""
    breakdown: dict[str, int] = {}

    for field in ("email", "phone", "name", "company", "need", "budget", "product_interest", "timeline"):
        if profile.get(field):
            breakdown[field] = WEIGHTS[field]

    if profile.get("timeline") and URGENT.search(profile["timeline"]):
        breakdown["urgent_timeline"] = WEIGHTS["urgent_timeline"]
    if demo_booked:
        breakdown["demo_booked"] = WEIGHTS["demo_booked"]

    score = sum(breakdown.values())
    if last_intent == "not_interested" and not demo_booked:
        score = min(score, 30)

    label = "hot" if score >= 70 else "warm" if score >= 40 else "cold"
    return score, label, breakdown
