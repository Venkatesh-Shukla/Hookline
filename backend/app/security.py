"""Access control for public deploys.

Model: anyone may explore with the fictional demo prospects (offline, free). Anything that spends
paid API calls on real people, or changes shared data, needs the owner's ACCESS_CODE; with none set, nobody has owner rights.
"""
from __future__ import annotations

import hmac

from fastapi import HTTPException, Request

from .config import settings

CODE_HEADER = "x-access-code"


def code_ok(supplied: str | None) -> bool:
    if not settings.access_code:
        return False  # no owner key configured: nobody gets owner rights
    return bool(supplied) and hmac.compare_digest(supplied.encode(), settings.access_code.encode())


def has_code(request: Request, body_code: str | None = None) -> bool:
    return code_ok(body_code or request.headers.get(CODE_HEADER))


def require_code(request: Request, body_code: str | None = None, what: str = "This action") -> None:
    if not has_code(request, body_code):
        raise HTTPException(401, f"{what} needs an access code on this public demo. "
                                 "The fictional demo prospects work without one.")


def client_ip(request: Request) -> str:
    """Client IP behind `trusted_proxy_hops` proxies. Entries left of those are client-controlled,
    so we read from the right instead of trusting the first X-Forwarded-For value."""
    hops = settings.trusted_proxy_hops
    fwd = request.headers.get("x-forwarded-for")
    if hops > 0 and fwd:
        parts = [p.strip() for p in fwd.split(",") if p.strip()]
        if parts:
            return parts[max(len(parts) - hops, 0)][:64]
    return request.client.host if request.client else "unknown"
