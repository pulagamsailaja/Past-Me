"""Response models for the public API.

Every text field below is either a date, a count, or words copied from
the user's own journal. The API never writes advice or interpretation.
"""

from datetime import date

from pydantic import BaseModel, Field


class Quote(BaseModel):
    entry_id: str
    title: str | None
    date: date
    text: str = Field(description="An excerpt of the user's own words")


class PastEcho(Quote):
    """An older entry that is close in meaning: 'you wrote about this before'."""

    similarity: float = Field(ge=-1, le=1)


class Theme(BaseModel):
    label: str = Field(description="The title (or date) of the entry that best represents the theme")
    entry_count: int = Field(ge=1)
    entry_ids: list[str]
    quote: Quote
    wrote_before: PastEcho | None = None


class WeekSummary(BaseModel):
    start: date
    end: date = Field(description="Last day of the week, inclusive")
    timezone: str = Field(description="IANA time zone the week's days were counted in")
    entry_count: int = Field(ge=0)
    days_journaled: int = Field(ge=0, le=7)
    themes: list[Theme]
