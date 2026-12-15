"""Security and audit events, one JSON line each on stdout (the hosting
platform keeps and searches stdout; on Railway: the service's Logs tab).

What is logged: sign-ins (success, failure, lockout), every 401/403/429,
and — in the admin API — every change a staff member makes and every export,
with who made it. Never logged: passwords, tokens, request bodies or query
strings. What someone typed at a failed sign-in is logged only as a short
keyed fingerprint (a mistyped password often lands in that field); repeated
failures for one account share the same fingerprint, so they can be spotted.
"""
import hashlib
import hmac
import json
import logging
import sys
from datetime import datetime, timezone

log = logging.getLogger("ecobel.security")
if not log.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def event(name: str, warning: bool = False, **fields) -> None:
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": name, **fields}
    log.log(logging.WARNING if warning else logging.INFO, json.dumps(record, ensure_ascii=False, default=str))


def fingerprint(identifier: str) -> str:
    """Short keyed hash of a sign-in identifier (not reversible without the key)."""
    from .auth import SECRET_KEY  # the service's own key; imported late to avoid a cycle
    return hmac.new(SECRET_KEY.encode(), identifier.encode(), hashlib.sha256).hexdigest()[:12]


def client_ip(scope) -> str | None:
    client = scope.get("client")
    return client[0] if client else None


class SecurityLogMiddleware:
    """Logs denied and throttled requests, and every staff change or export."""

    # Sign-in endpoints log their own outcome with more detail.
    SKIP_PATHS: tuple[str, ...] = ("/auth/login",)
    AUDIT_STAFF_ACTIONS = True
    MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        status = 500

        async def capture(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            self._log(scope, status)

    def _log(self, scope, status: int) -> None:
        method, path = scope["method"], scope["path"]
        if path in self.SKIP_PATHS:
            return
        ip = client_ip(scope)
        if status in (401, 403):
            event("access.denied", warning=True, method=method, path=path, status=status, ip=ip)
        elif status == 429:
            event("rate_limited", warning=True, method=method, path=path, ip=ip)
        staff = (scope.get("state") or {}).get("staff_user")
        if self.AUDIT_STAFF_ACTIONS and staff and (method in self.MUTATING or path.startswith("/reports/export")):
            event("admin.action", user=staff, method=method, path=path, status=status, ip=ip)
