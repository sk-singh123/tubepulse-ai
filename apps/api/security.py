"""Request guards for the public API: optional key check, per-IP limits and CORS origins."""

from collections import defaultdict, deque
import hmac
import time
from fastapi import Request
from src.config import setting

# Health and docs stay open so a Space or load balancer can probe them without the key.
OPEN_PATHS = {"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}


class SlidingWindowLimiter:
    """Counts requests per key over the last `window` seconds. In-process only."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def retry_after(self, key: str, now: float | None = None) -> int | None:
        """Record a hit and return seconds to wait if the key is over its limit."""
        now = time.monotonic() if now is None else now
        q = self.hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            return max(1, int(q[0] + self.window - now) + 1)
        q.append(now)
        if len(self.hits) > 10_000:
            # Drop idle clients so a scan from many IPs cannot grow this dict forever.
            for idle in [k for k, v in self.hits.items() if not v]:
                del self.hits[idle]
        return None


def client_ip(request: Request) -> str:
    # Only trust X-Forwarded-For when a known proxy sits in front (TRUST_PROXY_HEADERS=1);
    # otherwise any client could pick its own rate-limit bucket.
    if setting("TRUST_PROXY_HEADERS") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def key_is_valid(request: Request) -> bool:
    expected = setting("API_KEY")
    if not expected or request.url.path in OPEN_PATHS:
        return True
    supplied = request.headers.get("x-api-key", "")
    return hmac.compare_digest(supplied.encode(), expected.encode())


def cors_origins() -> list[str]:
    origins = [
        o.strip()
        for o in setting(
            "CORS_ORIGINS",
            "http://localhost:8501,http://127.0.0.1:8501,http://localhost:7860,http://127.0.0.1:7860",
        ).split(",")
        if o.strip()
    ]
    extension = setting("EXTENSION_ID").strip()
    if extension:
        origins.append("chrome-extension://" + extension)
    return origins
