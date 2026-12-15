"""The visitor's real address on hosts whose edge proxy sets X-Real-IP.

Rate limits and the guest-order limits key on request.client. Behind
Railway's edge every request arrives from a proxy address that changes and
is not published, so uvicorn's --forwarded-allow-ips can't name it. Railway's
edge instead overwrites X-Real-IP with the address it saw on every request
(any copy the client sent is replaced), and the edge is the only public way
in — so on Railway that header is the visitor's address.

TRUST_X_REAL_IP=true turns this on. Leave it off anywhere a client could
reach the app without going through such a proxy (local runs, Render, a
plain VPS), or a client could pick its own address per request.
"""
import ipaddress
import logging
import os


def _enabled() -> bool:
    return os.getenv("TRUST_X_REAL_IP", "").strip().lower() in ("1", "true", "yes")


TRUST_X_REAL_IP = _enabled()

if not TRUST_X_REAL_IP and os.getenv("RAILWAY_ENVIRONMENT_NAME"):
    logging.getLogger("uvicorn.error").warning(
        "Running on Railway without TRUST_X_REAL_IP=true: rate limits will see the edge proxy's "
        "address instead of each visitor's. Set TRUST_X_REAL_IP=true on this service."
    )


class RealClientIPMiddleware:
    """Replace the connection's peer address with X-Real-IP when enabled."""

    def __init__(self, app, enabled: bool | None = None):
        self.app = app
        self.enabled = TRUST_X_REAL_IP if enabled is None else enabled

    async def __call__(self, scope, receive, send):
        if self.enabled and scope["type"] in ("http", "websocket"):
            values = [v for k, v in scope.get("headers", []) if k == b"x-real-ip"]
            # Exactly one well-formed address, or leave the peer address alone.
            if len(values) == 1:
                try:
                    ip = str(ipaddress.ip_address(values[0].decode("latin-1").strip()))
                except ValueError:
                    ip = None
                if ip:
                    port = (scope.get("client") or (None, 0))[1]
                    scope["client"] = (ip, port)
        await self.app(scope, receive, send)
