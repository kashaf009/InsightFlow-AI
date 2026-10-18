"""Supabase-compatible JWT verification for protected FastAPI routes."""

from typing import Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidTokenError,
    PyJWKClientError,
)
from pydantic import BaseModel, ConfigDict, ValidationError

from ..config.settings import Settings, get_settings
from .errors import AppError, AuthConfigurationError, AuthenticationError

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    """The minimal identity exposed to route handlers."""

    model_config = ConfigDict(frozen=True)

    user_id: str


def _invalid_token() -> AuthenticationError:
    return AuthenticationError(
        "INVALID_TOKEN",
        "The access token is invalid or could not be verified.",
        "Sign in again and retry the request.",
    )


def _signing_key(token: str, settings: Settings) -> tuple[Any, str]:
    """Resolve a signing key and algorithm without permitting algorithm confusion."""

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise _invalid_token() from exc

    algorithm = header.get("alg")
    if not isinstance(algorithm, str) or algorithm not in settings.allowed_jwt_algorithms:
        raise _invalid_token()

    if settings.supabase_jwks_url:
        try:
            key = PyJWKClient(settings.supabase_jwks_url).get_signing_key_from_jwt(token).key
        except PyJWKClientError as exc:
            raise AppError(
                503,
                "AUTH_PROVIDER_UNAVAILABLE",
                "The token verification provider is temporarily unavailable.",
                "Retry the request shortly.",
            ) from exc
        return key, algorithm

    if settings.supabase_jwt_secret and algorithm == "HS256":
        return settings.supabase_jwt_secret, algorithm

    raise AuthConfigurationError()


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify signature, expiry, audience, required claims, and optional issuer."""

    key, algorithm = _signing_key(token, settings)
    options = {"require": ["exp", "sub", "aud"]}
    decode_kwargs: dict[str, Any] = {
        "algorithms": [algorithm],
        "audience": settings.supabase_jwt_audience,
        "options": options,
        "leeway": settings.jwt_clock_skew_seconds,
    }
    if settings.supabase_jwt_issuer:
        decode_kwargs["issuer"] = settings.supabase_jwt_issuer

    try:
        claims = jwt.decode(token, key, **decode_kwargs)
    except ExpiredSignatureError as exc:
        raise AuthenticationError(
            "TOKEN_EXPIRED",
            "The access token has expired.",
            "Sign in again and retry the request.",
        ) from exc
    except (InvalidAudienceError, InvalidIssuerError, InvalidTokenError) as exc:
        raise _invalid_token() from exc

    if not isinstance(claims, dict) or not isinstance(claims.get("sub"), str):
        raise _invalid_token()
    return claims


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    """FastAPI dependency that returns only the verified user identity."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError(
            "AUTH_REQUIRED",
            "Authentication is required for this resource.",
            "Sign in and send a Bearer access token, then retry.",
        )

    try:
        claims = decode_access_token(credentials.credentials, settings)
        return CurrentUser(user_id=claims["sub"])
    except (AppError, ValidationError):
        raise
    except (TypeError, ValueError, KeyError) as exc:
        raise _invalid_token() from exc
