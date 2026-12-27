"""An optional check of where requests come from (SHELF_ALLOWED_HOSTS), for a Shelf that runs
without a password on someone's own computer. Off unless it's set.

Any website open in the same browser can send forms to http://localhost:8000. With the names
Shelf is opened by listed, it refuses:

- requests for any other name, so a site can't point its own domain at this computer and
  read the library as if it were its own page (DNS rebinding);
- forms and other changes started by another site's page. The browser extension's are let
  through, as are those of apps, which don't say where they come from."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .auth import send_response
from .config import settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
EXTENSION_ORIGIN = r"^(moz|chrome|safari-web)-extension://.+$"  # also what CORS allows


def _host_name(host: str) -> str:
    """"localhost:8000" -> "localhost", "[::1]:8000" -> "::1"; "" if it makes no sense."""
    try:
        return (urlsplit(f"//{host}").hostname or "").lower()
    except ValueError:
        return ""


def refusal(method: str, host: str, origin: str | None) -> str | None:
    """Why a request is refused, or None if it's fine."""
    allowed = {h.strip().strip("[]").lower() for h in settings.allowed_hosts.split(",")
               if h.strip()}
    if not allowed:
        return None
    if _host_name(host) not in allowed:
        return "Shelf doesn't answer to this address. Add its name to SHELF_ALLOWED_HOSTS."
    # Browsers send Origin with every form; "null" stands for one they won't name.
    if method in SAFE_METHODS or origin is None or re.match(EXTENSION_ORIGIN, origin):
        return None
    _, sep, site = origin.partition("://")
    if sep and site.lower() == host.lower():
        return None
    return "This was sent by another website, so Shelf refused it."


class OriginMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and settings.allowed_hosts:
            headers = {k.lower(): v.decode("latin-1") for k, v in scope["headers"]}
            if why := refusal(scope["method"], headers.get(b"host", ""), headers.get(b"origin")):
                return await send_response(send, 403, {"detail": why})
        await self.app(scope, receive, send)
