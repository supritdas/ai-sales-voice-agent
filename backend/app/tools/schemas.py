import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class SaveCustomerInfoArgs(_Base):
    name: str | None = Field(None, max_length=100)
    email: str | None = Field(None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = Field(None, max_length=20, pattern=r"^[+\d][\d\s\-()]{5,19}$")
    company: str | None = Field(None, max_length=100)
    need: str | None = Field(None, max_length=300)
    budget: str | None = Field(None, max_length=100)
    timeline: str | None = Field(None, max_length=100)
    product_interest: str | None = Field(None, max_length=100)


class SearchProductsArgs(_Base):
    query: str = Field(min_length=2, max_length=200)


class CheckAvailabilityArgs(_Base):
    preferred_date: dt.date | None = None


class BookDemoArgs(_Base):
    slot: str = Field(pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
