import pytest

from app import auth


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_protected_route_rejects_missing_token(client):
    response = client.get("/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Token abc", "Bearer", "Bearer    "])
def test_protected_route_rejects_malformed_header(client, header):
    response = client.get("/me", headers={"Authorization": header})

    assert response.status_code == 401


def test_protected_route_rejects_token_supabase_refuses(client, monkeypatch):
    def refuse(token):
        raise RuntimeError("invalid JWT")

    monkeypatch.setattr(auth, "verify_access_token", refuse)

    response = client.get("/me", headers={"Authorization": "Bearer forged"})

    assert response.status_code == 401
    assert "invalid JWT" not in response.text  # the reason is never leaked


def test_user_id_comes_from_the_token(client, monkeypatch):
    monkeypatch.setattr(auth, "verify_access_token", lambda token: "user-from-token")

    response = client.get(
        "/me",
        headers={"Authorization": "Bearer good-token"},
        params={"user_id": "someone-else"},  # ignored: identity is never taken from the request
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": "user-from-token"}


def _preflight(client, origin):
    return client.options(
        "/summary/week",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )


def test_cors_allows_the_vite_dev_origin(client):
    response = _preflight(client, "http://localhost:5173")

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_refuses_other_origins(client):
    response = _preflight(client, "https://evil.example.com")

    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_come_from_the_environment(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("CORS_ORIGINS", "https://past-me.example.com/, http://localhost:5173")
    monkeypatch.setenv("FRONTEND_URL", "")
    get_settings.cache_clear()
    try:
        assert get_settings().allowed_origins == ["https://past-me.example.com", "http://localhost:5173"]
    finally:
        get_settings.cache_clear()
