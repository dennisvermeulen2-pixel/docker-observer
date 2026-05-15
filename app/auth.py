import hmac
import os

from fastapi import Header, HTTPException, status

_TOKEN = os.environ.get("OBSERVER_TOKEN", "")


def require_token(x_observer_token: str | None = Header(default=None)) -> None:
    if not _TOKEN:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="observer not configured: OBSERVER_TOKEN missing",
        )
    if not x_observer_token or not hmac.compare_digest(x_observer_token, _TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing X-Observer-Token",
        )
