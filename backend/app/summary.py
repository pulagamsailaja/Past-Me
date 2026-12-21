"""'Summarize my week' without a language model.

1. Count entries and distinct days.
2. Group the week's entries into themes by clustering their embeddings
   (cosine k-means with a deterministic start, so the same week always
   gives the same answer).
3. For each theme, quote the entry closest to the theme's center.
4. Look for an older entry close to that center: 'you wrote about this before'.

Every sentence in the output is the user's own. Nothing here interprets,
rates or advises. Past Me reminds. It never decides.
"""

import math
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone, tzinfo

import numpy as np

from app.memories import Entry, MemoryStore
from app.schemas import PastEcho, Quote, Theme, WeekSummary

MAX_THEMES = 3
MERGE_SIMILARITY = 0.60   # two clusters this close are one theme (real MiniLM topics sit ~0.25-0.35 apart)
ECHO_MIN_SIMILARITY = 0.40
ECHO_CANDIDATES = 3
QUOTE_MAX_CHARS = 220
KMEANS_MAX_ITERATIONS = 25


def journal_day(moment: datetime, tz: tzinfo = timezone.utc) -> date:
    # The frontend saves each entry at local noon, so its date in the user's zone is the day they picked.
    return moment.astimezone(tz).date()


def excerpt(text: str, limit: int = QUOTE_MAX_CHARS) -> str:
    """The start of the user's own text, cut at a sentence or word boundary."""
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    window = clean[:limit]
    sentence_end = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if sentence_end >= limit // 3:
        return window[: sentence_end + 1]
    word_end = window.rfind(" ")
    return (window[:word_end] if word_end > 0 else window).rstrip(",;:") + "…"


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def theme_count(n: int) -> int:
    return max(1, min(MAX_THEMES, math.ceil(n / 2)))


def cluster(vectors: np.ndarray, k: int) -> list[np.ndarray]:
    """Cosine k-means. Returns one array of member indexes per cluster, largest first."""
    n = len(vectors)
    k = min(k, n)
    similarity = vectors @ vectors.T

    # Deterministic start: the most central entry, then whichever entry is
    # least like any chosen center so far (farthest-point seeding).
    seeds = [int(np.argmax(similarity.mean(axis=1)))]
    while len(seeds) < k:
        closest = similarity[:, seeds].max(axis=1)
        closest[seeds] = np.inf
        seeds.append(int(np.argmin(closest)))
    centers = vectors[seeds]

    labels = None
    for _ in range(KMEANS_MAX_ITERATIONS):
        new_labels = np.argmax(vectors @ centers.T, axis=1)
        if labels is not None and np.array_equal(new_labels, labels):
            break
        labels = new_labels
        centers = _normalize(
            np.stack([vectors[labels == j].mean(axis=0) for j in range(len(centers)) if np.any(labels == j)])
        )
        labels = np.argmax(vectors @ centers.T, axis=1)

    groups = [np.flatnonzero(labels == j) for j in range(len(centers))]
    groups = [g for g in groups if len(g)]

    # Merge clusters whose centers are nearly the same: k-means always splits, themes should not.
    merged = True
    while merged and len(groups) > 1:
        merged = False
        group_centers = _normalize(np.stack([vectors[g].mean(axis=0) for g in groups]))
        pair_similarity = group_centers @ group_centers.T
        np.fill_diagonal(pair_similarity, -1)
        i, j = np.unravel_index(np.argmax(pair_similarity), pair_similarity.shape)
        if pair_similarity[i, j] >= MERGE_SIMILARITY:
            groups[i] = np.concatenate([groups[i], groups[j]])
            del groups[j]
            merged = True

    return sorted(groups, key=lambda g: (-len(g), int(g.min())))


def _quote(entry: Entry, tz: tzinfo) -> Quote:
    return Quote(
        entry_id=entry.id, title=entry.title, date=journal_day(entry.memory_date, tz), text=excerpt(entry.content)
    )


def _label(entry: Entry, tz: tzinfo) -> str:
    if entry.title and entry.title.strip():
        return entry.title.strip()
    day = journal_day(entry.memory_date, tz)
    return f"{day:%B} {day.day}, {day.year}"  # no %-d: Windows strftime doesn't support it


def summarize_week(
    *,
    user_id: str,
    start: date,
    tz: tzinfo,
    timezone_name: str,
    week_start: datetime,
    entries: list[Entry],
    store: MemoryStore,
    embed: Callable[[str], list[float]] | None,
) -> WeekSummary:
    end = start + timedelta(days=6)

    # Defense in depth: RLS already limits rows to this user; drop anything else anyway.
    mine = [e for e in entries if e.user_id == user_id and e.content.strip()]
    mine.sort(key=lambda e: e.memory_date)

    if not mine:
        return WeekSummary(
            start=start, end=end, timezone=timezone_name, entry_count=0, days_journaled=0, themes=[]
        )

    # Themes need a vector per entry. The browser stores one with every journal; older entries
    # without one are embedded here, unless the server runs without the model (embed is None).
    themed = [e for e in mine if e.embedding is not None or embed is not None]
    if not themed:
        return WeekSummary(
            start=start, end=end, timezone=timezone_name, entry_count=len(mine),
            days_journaled=len({journal_day(e.memory_date, tz) for e in mine}), themes=[],
        )
    vectors = _normalize(
        np.array([e.embedding if e.embedding is not None else embed(e.content) for e in themed], dtype=np.float64)
    )

    themes: list[Theme] = []
    week_ids = {e.id for e in mine}
    for members in cluster(vectors, theme_count(len(themed))):
        center = _normalize(vectors[members].mean(axis=0, keepdims=True))[0]
        representative = themed[int(members[np.argmax(vectors[members] @ center)])]

        wrote_before = None
        for match in store.most_similar_before(user_id, center.tolist(), week_start, ECHO_CANDIDATES):
            if match.id in week_ids or match.similarity < ECHO_MIN_SIMILARITY:
                continue
            wrote_before = PastEcho(
                entry_id=match.id,
                title=match.title,
                date=journal_day(match.memory_date, tz),
                text=excerpt(match.content),
                similarity=round(match.similarity, 3),
            )
            break

        themes.append(
            Theme(
                label=_label(representative, tz),
                entry_count=len(members),
                entry_ids=[themed[i].id for i in sorted(members)],
                quote=_quote(representative, tz),
                wrote_before=wrote_before,
            )
        )

    return WeekSummary(
        start=start,
        end=end,
        timezone=timezone_name,
        entry_count=len(mine),
        days_journaled=len({journal_day(e.memory_date, tz) for e in mine}),
        themes=themes,
    )
