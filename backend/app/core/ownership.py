"""Shared authenticated-user ownership helpers."""

from uuid import UUID

from .auth import CurrentUser
from .errors import AuthenticationError


def owner_id_for(user: CurrentUser) -> UUID:
    """Convert the verified Supabase subject claim to the schema UUID."""

    try:
        return UUID(user.user_id)
    except ValueError as exc:
        raise AuthenticationError(
            "INVALID_TOKEN",
            "The access token subject is invalid.",
            "Sign in again and retry the request.",
        ) from exc
