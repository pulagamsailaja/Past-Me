"""Supabase JWT verification.

Every protected route depends on `get_current_user`. The user id comes
only from the verified access token, never from the request body or a
query parameter, so a client cannot claim to be someone else.
"""

from dataclasses import dataclass
from functools import lru_cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client

from app.config import get_settings

# auto_error=False so we return our own 401 (FastAPI's default is 403).
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    access_token: str  # kept so later routes can query Supabase as this user (RLS applies)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache
def _supabase() -> Client:
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_anon_key)


def verify_access_token(token: str) -> str:
    """Ask Supabase Auth to validate the token and return its user id.

    Supabase checks the signature, the expiry, and that the session still
    exists (a signed-out token is rejected). Raises on any failure.
    """
    response = _supabase().auth.get_user(token)
    user = response.user if response else None
    if not user or not user.id:
        raise ValueError("token has no user")
    return str(user.id)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Missing bearer token")

    token = credentials.credentials.strip()
    if not token:
        raise _unauthorized("Missing bearer token")

    try:
        user_id = verify_access_token(token)
    except Exception:
        # Never echo the reason: it can leak details about the token.
        raise _unauthorized("Invalid or expired token") from None

    return CurrentUser(id=user_id, access_token=token)
