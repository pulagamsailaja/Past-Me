"""Tests for GET /summary/week. Supabase is replaced by an in-memory fake."""

from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from app import auth
from app import main as main_module
from app.main import app
from app.memories import Entry, Match, SupabaseMemoryStore, get_memory_store
from app.summary import excerpt

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"
WEEK = date(2026, 12, 7)  # Monday
AUTH = {"Authorization": "Bearer token-for-a"}


def vec(topic: int, wobble: int) -> list[float]:
    """384-dim vector pointing mostly at `topic`, nudged a little by `wobble`."""
    v = np.zeros(384)
    v[topic] = 1.0
    v[10 + wobble] = 0.15
    return (v / np.linalg.norm(v)).tolist()


def entry(entry_id, day_offset, content, *, user=USER_A, title=None, embedding=None):
    noon_chicago_in_utc = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc) + timedelta(days=day_offset)
    return Entry(
        id=entry_id,
        user_id=user,
        title=title,
        content=content,
        memory_date=noon_chicago_in_utc,
        embedding=embedding,
    )


class FakeStore:
    """Returns whatever rows it holds for the date range. It does NOT filter by
    user, so it behaves like a database whose RLS is broken: the API itself
    must still keep other people's rows out."""

    def __init__(self, entries=(), matches=()):
        self.entries = list(entries)
        self.matches = list(matches)
        self.calls = []

    def entries_between(self, user_id, start, end_exclusive):
        self.calls.append(("entries_between", user_id, start, end_exclusive))
        return [e for e in self.entries if start <= e.memory_date < end_exclusive]

    def most_similar_before(self, user_id, embedding, before, limit):
        self.calls.append(("most_similar_before", user_id, before, limit))
        return self.matches[:limit]


@pytest.fixture
def signed_in_as_a(monkeypatch):
    monkeypatch.setattr(auth, "verify_access_token", lambda token: USER_A)


@pytest.fixture
def use_store():
    def install(store):
        app.dependency_overrides[get_memory_store] = lambda: store
        return store

    yield install
    app.dependency_overrides.pop(get_memory_store, None)


# ---------------------------------------------------------------------------


def test_summary_requires_auth(client, use_store):
    store = use_store(FakeStore([entry("a1", 0, "secret")]))

    response = client.get("/summary/week")

    assert response.status_code == 401
    assert store.calls == []  # nothing was read


def test_empty_week(client, signed_in_as_a, use_store):
    use_store(FakeStore())

    response = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH)

    assert response.status_code == 200
    assert response.json() == {
        "start": "2026-12-07",
        "end": "2026-12-13",
        "timezone": "UTC",
        "entry_count": 0,
        "days_journaled": 0,
        "themes": [],
    }


def test_normal_week(client, signed_in_as_a, use_store, monkeypatch):
    work = [
        entry("w1", 0, "Long day on the Past Me backend. Docker finally built.", title="Docker day", embedding=vec(0, 1)),
        entry("w2", 1, "Pushed the summary API. Tests are green.", title="Shipping", embedding=vec(0, 2)),
        entry("w3", 3, "Pair-programmed the calendar fix with a friend.", embedding=vec(0, 3)),
    ]
    family = [
        entry("f1", 3, "Called Amma tonight and we laughed about old photos.", title="Call home", embedding=vec(1, 4)),
        # No stored embedding: the API must embed it itself.
        entry("f2", 5, "Video call with my sister, she showed me her garden.", title="Sister"),
    ]
    monkeypatch.setattr(main_module, "embed", lambda text: vec(1, 5))
    older = Match(
        id="old1",
        title="First commit",
        content="Started building Past Me today. Nervous but excited.",
        memory_date=datetime(2026, 9, 16, 18, tzinfo=timezone.utc),
        similarity=0.62,
    )
    store = use_store(FakeStore(work + family, matches=[older]))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert body["entry_count"] == 5
    assert body["days_journaled"] == 4  # Dec 7, 8, 10, 12
    assert [t["entry_count"] for t in body["themes"]] == [3, 2]

    work_theme, family_theme = body["themes"]
    assert set(work_theme["entry_ids"]) == {"w1", "w2", "w3"}
    assert set(family_theme["entry_ids"]) == {"f1", "f2"}
    assert work_theme["wrote_before"]["entry_id"] == "old1"
    assert work_theme["wrote_before"]["date"] == "2026-09-16"

    # Older entries are searched strictly before the week starts.
    echo_calls = [c for c in store.calls if c[0] == "most_similar_before"]
    assert all(call[2] == datetime(2026, 12, 7, tzinfo=timezone.utc) for call in echo_calls)


def test_quotes_are_only_the_users_own_words(client, signed_in_as_a, use_store):
    week = [
        entry("a1", 0, "I finished the Dockerfile and it felt good.", embedding=vec(0, 1)),
        entry("a2", 2, "Quiet evening, made rasam and read.", embedding=vec(1, 2)),
    ]
    use_store(FakeStore(week))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    contents = {e.id: e.content for e in week}
    for theme in body["themes"]:
        quote = theme["quote"]
        assert quote["text"].rstrip("…") in contents[quote["entry_id"]]


def test_other_users_entries_never_appear(client, signed_in_as_a, use_store):
    mine = entry("a1", 0, "My own note about the API.", embedding=vec(0, 1))
    theirs = entry("b1", 1, "B's private diary: do not show this.", user=USER_B, title="B secret", embedding=vec(0, 2))
    use_store(FakeStore([mine, theirs]))  # the store leaks B's row on purpose

    response = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH)

    assert response.status_code == 200
    assert response.json()["entry_count"] == 1
    assert "b1" not in response.text
    assert "B's private diary" not in response.text
    assert "B secret" not in response.text


def test_one_topic_week_is_one_theme(client, signed_in_as_a, use_store):
    """k-means always splits into k groups; near-identical groups must be merged back."""
    week = [entry(f"a{i}", i, f"Worked on the API, part {i}.", embedding=vec(0, i)) for i in range(4)]
    use_store(FakeStore(week))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert len(body["themes"]) == 1
    assert body["themes"][0]["entry_count"] == 4


def test_weak_matches_are_not_shown_as_wrote_before(client, signed_in_as_a, use_store):
    weak = Match("old2", "Unrelated", "Grocery list.", datetime(2026, 8, 1, 18, tzinfo=timezone.utc), 0.12)
    use_store(FakeStore([entry("a1", 0, "Hello", embedding=vec(0, 1))], matches=[weak]))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert body["themes"][0]["wrote_before"] is None


def test_default_week_is_last_7_days(client, signed_in_as_a, use_store):
    store = use_store(FakeStore())

    body = client.get("/summary/week", headers=AUTH).json()

    today = datetime.now(timezone.utc).date()
    assert body["start"] == str(today - timedelta(days=6))
    assert body["end"] == str(today)
    week_start = datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=timezone.utc)
    assert store.calls == [("entries_between", USER_A, week_start, week_start + timedelta(days=7))]


def test_bad_start_date_is_rejected(client, signed_in_as_a, use_store):
    use_store(FakeStore())

    response = client.get("/summary/week", params={"start": "last week"}, headers=AUTH)

    assert response.status_code == 422


def test_supabase_queries_run_as_the_user(monkeypatch):
    """The real store must use the caller's token and the anon key, plus a user_id filter."""
    recorded = {}

    class FakeQuery:
        def __getattr__(self, name):
            def step(*args):
                recorded.setdefault("steps", []).append((name, args))
                return self
            return step

        def execute(self):
            return type("Result", (), {"data": []})()

    class FakePostgrest:
        def auth(self, token):
            recorded["token"] = token

    class FakeClient:
        postgrest = FakePostgrest()

        def table(self, name):
            recorded["table"] = name
            return FakeQuery()

    def fake_create_client(url, key):
        recorded["key"] = key
        return FakeClient()

    monkeypatch.setattr("app.memories.create_client", fake_create_client)

    store = SupabaseMemoryStore.for_user("token-for-a")
    monday = datetime(2026, 12, 7, tzinfo=timezone.utc)
    store.entries_between(USER_A, monday, monday + timedelta(days=7))

    assert recorded["token"] == "token-for-a"
    assert recorded["key"] == "test-anon-key"  # the public key, never a service role key
    assert recorded["table"] == "memories"
    assert ("eq", ("user_id", USER_A)) in recorded["steps"]
    assert ("gte", ("memory_date", "2026-12-07T00:00:00+00:00")) in recorded["steps"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Short and sweet.", "Short and sweet."),
        # A long enough first sentence: cut right after it.
        ("This first sentence is long enough to stand on its own as a quote from the week. " + "x " * 150,
         "This first sentence is long enough to stand on its own as a quote from the week."),
        # A very short first sentence: keep going and cut at a word instead.
        ("Hi. " + "word " * 100, "Hi. " + ("word " * 43).strip() + "…"),
        ("word " * 100, ("word " * 44).strip() + "…"),
    ],
)
def test_excerpt_cuts_cleanly(text, expected):
    assert excerpt(text) == expected


# --- Time zones ------------------------------------------------------------

CHICAGO = "America/Chicago"


def test_late_evening_entry_lands_on_the_users_local_day(client, signed_in_as_a, use_store):
    """Sunday 9 pm in Chicago is already Monday 03:00 UTC."""
    sunday_night = Entry(
        id="late", user_id=USER_A, title="Sunday night", content="Wrote late after the long call.",
        memory_date=datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc), embedding=vec(0, 1),
    )
    use_store(FakeStore([sunday_night]))

    local = client.get("/summary/week", params={"start": "2026-12-07", "tz": CHICAGO}, headers=AUTH).json()
    utc = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert local["timezone"] == CHICAGO
    assert local["entry_count"] == 1                     # Dec 13 in Chicago: inside Dec 7-13
    assert local["themes"][0]["quote"]["date"] == "2026-12-13"
    assert utc["entry_count"] == 0                       # Dec 14 in UTC: next week


def test_week_bounds_are_local_midnights(client, signed_in_as_a, use_store):
    store = use_store(FakeStore())

    client.get("/summary/week", params={"start": "2026-12-07", "tz": CHICAGO}, headers=AUTH)

    _, _, start, end = store.calls[0]
    assert start.astimezone(timezone.utc) == datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)
    assert end.astimezone(timezone.utc) == datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)


def test_daylight_saving_week_is_167_hours(client, signed_in_as_a, use_store):
    """US clocks spring forward on 14 March 2027: that local week is an hour short."""
    store = use_store(FakeStore())

    client.get("/summary/week", params={"start": "2027-03-08", "tz": CHICAGO}, headers=AUTH)

    _, _, start, end = store.calls[0]
    # Measure in UTC: Python subtracts two datetimes in the same zone as wall-clock time (7 days).
    assert end.astimezone(timezone.utc) - start.astimezone(timezone.utc) == timedelta(hours=167)
    assert end.astimezone(timezone.utc) == datetime(2027, 3, 15, 5, 0, tzinfo=timezone.utc)


def test_older_entries_are_searched_before_the_local_week_start(client, signed_in_as_a, use_store):
    store = use_store(FakeStore([entry("a1", 0, "Hello", embedding=vec(0, 1))]))

    client.get("/summary/week", params={"start": "2026-12-07", "tz": CHICAGO}, headers=AUTH)

    before = [c[2] for c in store.calls if c[0] == "most_similar_before"]
    assert before == [datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)]


def test_default_week_uses_today_in_the_users_zone(client, signed_in_as_a, use_store):
    store = use_store(FakeStore())

    body = client.get("/summary/week", params={"tz": "Pacific/Kiritimati"}, headers=AUTH).json()

    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("Pacific/Kiritimati")).date()  # UTC+14: often a day ahead of UTC
    assert body["end"] == str(today)
    assert body["timezone"] == "Pacific/Kiritimati"


@pytest.mark.parametrize("bad", ["Mars/Olympus_Mons", "../../etc/passwd", "America/", "x" * 65])
def test_unknown_time_zone_is_rejected(client, signed_in_as_a, use_store, bad):
    store = use_store(FakeStore())

    response = client.get("/summary/week", params={"tz": bad}, headers=AUTH)

    assert response.status_code == 422
    assert store.calls == []  # nothing was read


# --- Running without the model (small hosts) -------------------------------


@pytest.fixture
def without_model(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("EMBED_MISSING_ENTRIES", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_without_model_entries_missing_vectors_are_counted_not_themed(
    client, signed_in_as_a, use_store, monkeypatch, without_model
):
    def must_not_embed(text):
        raise AssertionError("the model must not be used when EMBED_MISSING_ENTRIES=false")

    monkeypatch.setattr(main_module, "embed", must_not_embed)
    use_store(FakeStore([
        entry("a1", 0, "Has a stored vector.", embedding=vec(0, 1)),
        entry("a2", 1, "Saved long ago without a vector."),
    ]))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert body["entry_count"] == 2
    assert body["days_journaled"] == 2
    assert [t["entry_ids"] for t in body["themes"]] == [["a1"]]


def test_without_model_a_week_with_no_vectors_still_counts(client, signed_in_as_a, use_store, without_model):
    use_store(FakeStore([entry("a1", 0, "No vector here.")]))

    body = client.get("/summary/week", params={"start": "2026-12-07"}, headers=AUTH).json()

    assert body["entry_count"] == 1
    assert body["themes"] == []


def test_health_reports_the_model_mode(client, without_model):
    assert client.get("/health").json()["embeds_missing_entries"] is False
