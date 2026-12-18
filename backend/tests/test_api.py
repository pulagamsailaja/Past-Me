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
