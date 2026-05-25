import pybreaker
import structlog
from fastapi import HTTPException, status
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

import httpx

from .config import get_settings

logger = structlog.get_logger(__name__)

# Opens after 5 consecutive *network* failures; resets after 60 s.
# HTTPException (e.g. 401 bad token) is excluded — credential errors are
# expected behaviour and must not trip the breaker.
_auth_breaker = pybreaker.CircuitBreaker(
    fail_max=5,
    reset_timeout=60,
    name="auth-service",
    excluded_exceptions=[HTTPException],
)


class _NetworkError(Exception):
    """Raised on 5xx or connection errors — triggers tenacity retry."""


@retry(
    retry=retry_if_exception_type(_NetworkError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    reraise=True,
)
async def _call_auth_me(token: str) -> dict:
    """Inner function — retried on network errors. Do not call directly."""
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{settings.auth_service_url}/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.RequestError as exc:
        logger.warning("auth_service_unreachable", error=str(exc))
        raise _NetworkError(str(exc)) from exc

    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    if response.status_code != status.HTTP_200_OK:
        logger.warning("auth_service_error", status_code=response.status_code)
        raise _NetworkError(f"Auth service returned {response.status_code}")

    return response.json()


async def validate_token_and_get_user(token: str) -> dict:
    """
    Validate a JWT by calling Auth Service GET /auth/me.
    Returns: {id: str, email: str, role: str}

    Raises HTTPException(401) on invalid/expired token.
    Raises HTTPException(503) if auth service is unreachable after 3 retries,
    or if the circuit breaker is open (too many recent failures).
    """
    try:
        return await _auth_breaker.call_async(_call_auth_me, token)
    except pybreaker.CircuitBreakerError:
        logger.error("auth_circuit_breaker_open")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again shortly.",
        )
    except _NetworkError as exc:
        logger.error("auth_service_unavailable_after_retries", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again shortly.",
        ) from exc
