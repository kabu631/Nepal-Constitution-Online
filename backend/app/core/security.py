"""Admin sign-in and request limits."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque

import jwt
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import HTTPException, Request
from fastapi.security.utils import get_authorization_scheme_param

from .config import settings


_ARGON = "argon2id:"


def _argon2id(password: str, salt: bytes) -> bytes:
    """19 MiB, two passes, one lane: the settings that OWASP recommends for a web server."""
    return Argon2id(salt=salt, length=32, iterations=2, lanes=1, memory_cost=19 * 1024).derive(password.encode())


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return _ARGON + base64.b64encode(salt + _argon2id(password, salt)).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        raw = base64.b64decode(stored.removeprefix(_ARGON))
    except ValueError:
        return False
    if len(raw) < 48:  # empty or damaged
        return False
    if stored.startswith(_ARGON):
        return hmac.compare_digest(_argon2id(password, raw[:16]), raw[16:])
    # an administrator password set before Argon2id was used
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=raw[:16], n=2**14, r=8, p=1), raw[16:])


def issue_token() -> str:
    return jwt.encode({"sub": "admin", "exp": int(time.time()) + settings.admin_token_hours * 3600}, settings.admin_token_secret, algorithm="HS256")


def require_admin(request: Request) -> str:
    scheme, token = get_authorization_scheme_param(request.headers.get("Authorization"))
    if not settings.admin_token_secret or scheme.lower() != "bearer":
        raise HTTPException(401, "Administrator sign-in required")
    try:
        return jwt.decode(token, settings.admin_token_secret, algorithms=["HS256"])["sub"]
    except jwt.InvalidTokenError as e:
        raise HTTPException(401, "Your session has expired. Sign in again.") from e


class RateLimit:
    """Sliding one-minute window per client address. One process only; put a proxy limit in front to scale out."""

    def __init__(self, limit):
        self.limit = limit
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def __call__(self, request: Request) -> None:
        now, key = time.monotonic(), request.client.host if request.client else "?"
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.limit():
                raise HTTPException(429, "Too many requests. Wait a minute and try again.", headers={"Retry-After": "60"})
            q.append(now)
            if len(self.hits) > 10_000:
                self.hits = defaultdict(deque, {k: v for k, v in self.hits.items() if v and now - v[-1] < 60})


general_limit = RateLimit(lambda: settings.rate_limit_per_minute)
model_limit = RateLimit(lambda: settings.chat_rate_limit_per_minute)
login_limit = RateLimit(lambda: 5)
