"""Reads journal entries from Supabase as the signed-in user.

The client is created with the public anon key and the caller's own
access token, never the service role key. Postgres therefore runs every
query as that user, and the row-level security policies decide what comes
back. The explicit user_id filters below are a second layer, not the only one.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Protocol

from fastapi import Depends
from supabase import Client, create_client

from app.auth import CurrentUser, get_current_user
from app.config import get_settings

MAX_ENTRIES_PER_WEEK = 200


@dataclass(frozen=True)
class Entry:
    id: str
    user_id: str
    title: str | None
    content: str
    memory_date: datetime
    embedding: list[float] | None


@dataclass(frozen=True)
class Match:
    id: str
    title: str | None
    content: str
    memory_date: datetime
    similarity: float


class MemoryStore(Protocol):
    def entries_between(self, user_id: str, start: datetime, end_exclusive: datetime) -> list[Entry]: ...

    def most_similar_before(
        self, user_id: str, embedding: list[float], before: datetime, limit: int
    ) -> list[Match]: ...

    def entries_without_embedding(self, user_id: str, limit: int) -> list[Entry]: ...

    def save_embedding(self, user_id: str, entry_id: str, embedding: list[float]) -> bool: ...


def _utc_iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(f"{x:.7f}" for x in embedding) + "]"


def _parse_embedding(value) -> list[float] | None:
    # PostgREST returns pgvector columns as text: "[0.1,0.2,...]"
    if value is None:
        return None
    if isinstance(value, str):
        value = json.loads(value)
    return [float(x) for x in value]


class SupabaseMemoryStore:
    def __init__(self, client: Client):
        self._client = client

    @classmethod
    def for_user(cls, access_token: str) -> "SupabaseMemoryStore":
        settings = get_settings()
        client = create_client(settings.supabase_url, settings.supabase_anon_key)
        client.postgrest.auth(access_token)  # every query now runs as this user
        return cls(client)

    def entries_between(self, user_id: str, start: datetime, end_exclusive: datetime) -> list[Entry]:
        result = (
            self._client.table("memories")
            .select("id, user_id, title, content, memory_date, embedding")
            .eq("user_id", user_id)
            .gte("memory_date", _utc_iso(start))
            .lt("memory_date", _utc_iso(end_exclusive))
            .order("memory_date")
            .limit(MAX_ENTRIES_PER_WEEK)
            .execute()
        )
        return [
            Entry(
                id=str(row["id"]),
                user_id=str(row["user_id"]),
                title=row.get("title"),
                content=row.get("content") or "",
                memory_date=_parse_timestamp(row["memory_date"]),
                embedding=_parse_embedding(row.get("embedding")),
            )
            for row in result.data or []
        ]

    def entries_without_embedding(self, user_id: str, limit: int) -> list[Entry]:
        """The caller's journals that have no stored vector yet, oldest first."""
        result = (
            self._client.table("memories")
            .select("id, user_id, title, content, memory_date, embedding")
            .eq("user_id", user_id)
            .is_("embedding", "null")
            .order("memory_date")
            .limit(limit)
            .execute()
        )
        return [_entry(row) for row in result.data or []]

    def save_embedding(self, user_id: str, entry_id: str, embedding: list[float]) -> bool:
        """Store one vector. RLS (and the user_id filter) mean only the caller's own row can change."""
        result = (
            self._client.table("memories")
            .update({"embedding": _vector_literal(embedding)})
            .eq("id", entry_id)
            .eq("user_id", user_id)
            .execute()
        )
        return bool(result.data)

    def most_similar_before(
        self, user_id: str, embedding: list[float], before: datetime, limit: int
    ) -> list[Match]:
        result = self._client.rpc(
            "match_memories",
            {
                "query_embedding": _vector_literal(embedding),
                "match_user_id": user_id,  # the function also requires auth.uid() = this id
                "before_date": _utc_iso(before),
                "match_count": limit,
            },
        ).execute()
        return [
            Match(
                id=str(row["id"]),
                title=row.get("title"),
                content=row.get("content") or "",
                memory_date=_parse_timestamp(row["memory_date"]),
                similarity=float(row["similarity"]),
            )
            for row in result.data or []
        ]


def _entry(row: dict) -> Entry:
    return Entry(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        title=row.get("title"),
        content=row.get("content") or "",
        memory_date=_parse_timestamp(row["memory_date"]),
        embedding=_parse_embedding(row.get("embedding")),
    )


def get_memory_store(user: CurrentUser = Depends(get_current_user)) -> MemoryStore:
    return SupabaseMemoryStore.for_user(user.access_token)


def week_bounds(start: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[local midnight of start, local midnight 7 days later), as aware datetimes.

    zoneinfo handles daylight saving: a week that springs forward is 167 hours long.
    """
    begin = datetime.combine(start, time.min, tzinfo=tz)
    end = datetime.combine(start + timedelta(days=7), time.min, tzinfo=tz)
    return begin, end
