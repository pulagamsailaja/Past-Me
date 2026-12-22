"""POST /embeddings/backfill: embed the caller's own journals that have no vector."""

from datetime import datetime, timezone

import pytest

from app import auth
from app import main as main_module
from app.main import app
from app.memories import Entry, get_memory_store

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"
AUTH = {"Authorization": "Bearer token-for-a"}


def entry(entry_id, user=USER_A, content="Some words."):
    return Entry(entry_id, user, None, content, datetime(2026, 9, 1, 18, tzinfo=timezone.utc), None)


class BackfillStore:
    """Like a database whose RLS is broken: it returns every user's rows."""

    def __init__(self, rows):
        self.rows = rows
        self.saved = {}
        self.limits = []

    def entries_without_embedding(self, user_id, limit):
        self.limits.append(limit)
        return [r for r in self.rows if r.id not in self.saved][:limit]

    def save_embedding(self, user_id, entry_id, embedding):
        self.saved[entry_id] = (user_id, embedding)
        return True


@pytest.fixture
def signed_in_as_a(monkeypatch):
    monkeypatch.setattr(auth, "verify_access_token", lambda token: USER_A)


@pytest.fixture
def fake_model(monkeypatch):
    calls = []

    def embed_many(texts):
        calls.append(list(texts))
        return [[float(len(t))] * 384 for t in texts]

    monkeypatch.setattr(main_module, "embed_many", embed_many)
    return calls


@pytest.fixture
def use_store():
    def install(store):
        app.dependency_overrides[get_memory_store] = lambda: store
        return store

    yield install
    app.dependency_overrides.pop(get_memory_store, None)


def test_backfill_requires_auth(client, use_store):
    store = use_store(BackfillStore([entry("a1")]))

    assert client.post("/embeddings/backfill").status_code == 401
    assert store.saved == {}


def test_embeds_and_saves_the_callers_journals(client, signed_in_as_a, use_store, fake_model):
    store = use_store(BackfillStore([entry("a1", content="first"), entry("a2", content="second one")]))

    body = client.post("/embeddings/backfill", headers=AUTH).json()

    assert body == {"found": 2, "embedded": 2, "dry_run": False, "more_remaining": False}
    assert set(store.saved) == {"a1", "a2"}
    assert all(user == USER_A and len(vec) == 384 for user, vec in store.saved.values())


def test_never_touches_another_users_journal(client, signed_in_as_a, use_store, fake_model):
    store = use_store(BackfillStore([entry("a1"), entry("b1", user=USER_B, content="B's private words")]))

    body = client.post("/embeddings/backfill", headers=AUTH).json()

    assert body["embedded"] == 1
    assert "b1" not in store.saved
    assert all("B's private words" not in text for batch in fake_model for text in batch)


def test_dry_run_counts_without_changing_anything(client, signed_in_as_a, use_store, fake_model):
    store = use_store(BackfillStore([entry("a1"), entry("a2")]))

    body = client.post("/embeddings/backfill", params={"dry_run": "true"}, headers=AUTH).json()

    assert body == {"found": 2, "embedded": 0, "dry_run": True, "more_remaining": False}
    assert store.saved == {} and fake_model == []


def test_works_in_batches_and_reports_more_remaining(client, signed_in_as_a, use_store, fake_model):
    store = use_store(BackfillStore([entry(f"a{i}") for i in range(40)]))

    first = client.post("/embeddings/backfill", params={"limit": 30}, headers=AUTH).json()
    second = client.post("/embeddings/backfill", params={"limit": 30}, headers=AUTH).json()

    assert first["embedded"] == 30 and first["more_remaining"] is True
    assert second["embedded"] == 10 and second["more_remaining"] is False
    assert [len(batch) for batch in fake_model] == [16, 14, 10]


@pytest.mark.parametrize("limit", ["0", "201", "lots"])
def test_limit_is_bounded(client, signed_in_as_a, use_store, limit):
    use_store(BackfillStore([]))

    assert client.post("/embeddings/backfill", params={"limit": limit}, headers=AUTH).status_code == 422


def test_refuses_when_the_server_runs_without_the_model(client, signed_in_as_a, use_store, monkeypatch):
    from app.config import get_settings

    store = use_store(BackfillStore([entry("a1")]))
    monkeypatch.setenv("EMBED_MISSING_ENTRIES", "false")
    get_settings.cache_clear()
    try:
        response = client.post("/embeddings/backfill", headers=AUTH)
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert store.saved == {}


def test_supabase_update_runs_as_the_user_and_filters_by_owner(monkeypatch):
    from app.memories import SupabaseMemoryStore

    recorded = {"steps": []}

    class FakeQuery:
        def __getattr__(self, name):
            def step(*args):
                recorded["steps"].append((name, args))
                return self
            return step

        def execute(self):
            updated = any(name == "update" for name, _ in recorded["steps"][-4:])
            return type("Result", (), {"data": [{"id": "a1"}] if updated else []})()

    class FakeClient:
        class postgrest:
            @staticmethod
            def auth(token):
                recorded["token"] = token

        def table(self, name):
            return FakeQuery()

    monkeypatch.setattr("app.memories.create_client", lambda url, key: (recorded.update(key=key), FakeClient())[1])

    store = SupabaseMemoryStore.for_user("token-for-a")
    assert store.save_embedding(USER_A, "a1", [0.5] * 384) is True
    store.entries_without_embedding(USER_A, 10)

    assert recorded["token"] == "token-for-a" and recorded["key"] == "test-anon-key"
    assert ("eq", ("id", "a1")) in recorded["steps"]
    assert recorded["steps"].count(("eq", ("user_id", USER_A))) == 2  # the update and the select
    assert ("is_", ("embedding", "null")) in recorded["steps"]
    update = next(args for name, args in recorded["steps"] if name == "update")
    assert update[0]["embedding"].startswith("[0.5000000,") and update[0]["embedding"].count(",") == 383
