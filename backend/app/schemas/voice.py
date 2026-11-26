from pydantic import BaseModel, Field


class StartRequest(BaseModel):
    consent: bool


class StartResponse(BaseModel):
    session_id: str
    greeting: str


class TurnResponse(BaseModel):
    transcript: str
    reply: str


class EndRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


class EndResponse(BaseModel):
    summary: str | None = None
    lead_score: int = 0
    lead_label: str | None = None
    sentiment: str | None = None
    next_step: str | None = None
    appointment: str | None = None
