"""Production hardening shared by the app: environment switch, startup
checks, and security headers on every response.

ENVIRONMENT=production (backend/.env) turns on the strict behaviour; the
default ("development") keeps local work unchanged.
"""
import hashlib
import json
import logging
import os

from starlette.middleware.base import BaseHTTPMiddleware

ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
IS_PRODUCTION = ENVIRONMENT == "production"

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "0.0.0.0")

# SHA-256 fingerprints of signing keys that were published in the git history
# of these (public) repositories. A key on this list is not a secret: anyone
# can sign valid login tokens with it. Production refuses to start with one;
# local development logs a warning until the key is rotated.
_PUBLISHED_SECRET_KEYS = {
    "be120ac5ba085c5f3acc6709e3e2e8a77e919c931f9038b417014199f5266645",  # dev default committed in early auth.py (removed 2026-10-07)
}


def is_published_secret(secret_key: str) -> bool:
    return hashlib.sha256(secret_key.encode()).hexdigest() in _PUBLISHED_SECRET_KEYS



def check_production_config(secret_key: str, origins: list[str], database_url: str) -> None:
    """Refuse to start in production with settings that are only safe locally."""
    if not IS_PRODUCTION:
        if is_published_secret(secret_key):
            logging.getLogger(__name__).warning(
                "SECRET_KEY is a key published in git history — anyone can forge login tokens "
                "for this server. Generate a new one (python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
            )
        return
    problems = []
    if is_published_secret(secret_key):
        problems.append("SECRET_KEY was published in git history and must be replaced with a new random value")
    if database_url.startswith("sqlite"):
        # A missing DATABASE_URL silently falls back to a local SQLite file —
        # on a hosting platform that's an empty, throwaway database.
        problems.append("DATABASE_URL must point at the shared PostgreSQL database (not SQLite)")
    if len(secret_key) < 32:
        problems.append("SECRET_KEY must be a random value of at least 32 characters")
    if not origins or any(not o.startswith("https://") or any(h in o for h in _LOCAL_HOSTS) for o in origins):
        problems.append("FRONTEND_ORIGINS must list the public https origin(s) only (no localhost)")
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems) + ".")


# OpenAPI docs describe every endpoint — useful locally, not public in production.
DOCS_SETTINGS = {"docs_url": None, "redoc_url": None, "openapi_url": None} if IS_PRODUCTION else {}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Headers for a JSON API: never sniffed, framed or cached by shared
    caches (responses can contain personal/order data)."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Cache-Control", "no-store")
        if IS_PRODUCTION:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response



class BodySizeLimitMiddleware:
    """Rejects request bodies over a size limit with 413, before they are read
    into memory. FastAPI otherwise buffers the whole body — even for a request
    that will fail authentication or validation — so one large anonymous
    request could exhaust the server's memory.

    - A declared Content-Length over the limit is refused at once (the server
      itself stops a body from running past the length it declared).
    - A body with no Content-Length (chunked) is read here up to the limit:
      over it, 413; within it, the bytes are passed on unchanged.
    MAX_REQUEST_BYTES overrides the default limit."""

    MESSAGE = "حجم البيانات المبعوتة أكبر من المسموح"

    def __init__(self, app, max_bytes: int):
        self.app = app
        try:
            self.max_bytes = int(os.getenv("MAX_REQUEST_BYTES", max_bytes))
        except ValueError:
            self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = None
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    return await self._reject(send, 400, "طول البيانات المبعوتة مش صحيح")
                break
        if declared is not None:
            if declared > self.max_bytes:
                return await self._reject(send, 413, self.MESSAGE)
            return await self.app(scope, receive, send)

        # No declared length: read at most max_bytes + 1, then decide.
        messages, size = [], 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break  # client went away
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                return await self._reject(send, 413, self.MESSAGE)
            if not message.get("more_body", False):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(send, status: int, detail: str):
        body = json.dumps({"detail": detail}, ensure_ascii=False).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode()),
                                (b"connection", b"close")]})
        await send({"type": "http.response.body", "body": body})
