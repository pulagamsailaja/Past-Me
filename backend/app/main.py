"""Past Me API: the future "summarize my week" service.

Past Me reminds. It never decides.
"""

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.embeddings import embed, embed_many, get_model, is_model_loaded
from app.memories import MemoryStore, get_memory_store, week_bounds
from app.schemas import BackfillResult, WeekSummary
from app.summary import summarize_week


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()  # raises now, not on the first request, if .env is incomplete
    if settings.load_model_on_startup:
        await run_in_threadpool(get_model)
    yield


app = FastAPI(title="Past Me API", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().allowed_origins,
    allow_credentials=False,  # auth is a bearer header, not cookies
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness check for Docker and uptime monitors. No auth, no database call."""
    return {
        "status": "ok",
        "model_loaded": is_model_loaded(),
        "embeds_missing_entries": get_settings().embed_missing_entries,
    }


@app.get("/me", tags=["auth"])
def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    """Smallest protected route: proves the token was verified and shows whose it is."""
    return {"user_id": user.id}


BACKFILL_BATCH = 16


@app.post("/embeddings/backfill", tags=["embeddings"], response_model=BackfillResult)
def backfill_embeddings(
    limit: int = Query(default=50, ge=1, le=200, description="Most journals to embed in this call"),
    dry_run: bool = Query(default=False, description="Only count; change nothing"),
    user: CurrentUser = Depends(get_current_user),
    store: MemoryStore = Depends(get_memory_store),
) -> BackfillResult:
    """Embed the caller's own journals that have no stored vector. Safe to repeat.

    Runs with the caller's token, so RLS limits it to their own rows: no
    service-role key is needed, and nobody can touch another person's journals.
    """
    if not get_settings().embed_missing_entries:
        raise HTTPException(status_code=503, detail="This server is running without the embedding model.")

    rows = store.entries_without_embedding(user.id, limit)
    entries = [e for e in rows if e.user_id == user.id and e.content.strip()]

    embedded = 0
    if not dry_run:
        for i in range(0, len(entries), BACKFILL_BATCH):
            batch = entries[i : i + BACKFILL_BATCH]
            for entry, vector in zip(batch, embed_many([e.content for e in batch])):
                embedded += store.save_embedding(user.id, entry.id, vector)

    return BackfillResult(
        found=len(entries), embedded=embedded, dry_run=dry_run, more_remaining=len(rows) == limit
    )


def resolve_timezone(name: str) -> ZoneInfo:
    """An IANA zone such as America/Chicago, or a 422 that says what was wrong."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(
            status_code=422,
            detail=f"Unknown time zone '{name[:64]}'. Use an IANA name such as America/Chicago.",
        ) from None


@app.get("/summary/week", tags=["summary"], response_model=WeekSummary)
def summary_week(
    start: date | None = Query(
        default=None,
        description="First day of the week (YYYY-MM-DD) in `tz`. Defaults to the last 7 days, including today.",
    ),
    tz: str = Query(
        default="UTC",
        max_length=64,
        description="IANA time zone for the week's days, e.g. America/Chicago. Defaults to UTC.",
    ),
    user: CurrentUser = Depends(get_current_user),
    store: MemoryStore = Depends(get_memory_store),
) -> WeekSummary:
    """Counts, themes and quotes from the caller's own week. No advice, no generated text."""
    zone = resolve_timezone(tz)
    if start is None:
        start = datetime.now(zone).date() - timedelta(days=6)
    week_start, week_end_exclusive = week_bounds(start, zone)
    entries = store.entries_between(user.id, week_start, week_end_exclusive)
    return summarize_week(
        user_id=user.id,
        start=start,
        tz=zone,
        timezone_name=zone.key,
        week_start=week_start,
        entries=entries,
        store=store,
        embed=embed if get_settings().embed_missing_entries else None,
    )
