"""Reader accounts: an email address, a password, and one-time codes to prove the address.

Accounts are optional. A reader without one is known only by a random id kept in the browser; on signing in, what was
saved under that id moves to the account. Passwords, codes and session keys are stored only as hashes.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ingestion.normalizers.text import to_ascii_digits

from ..core.config import settings
from ..core.security import hash_password, verify_password
from ..models import Bookmark, OneTimeCode, QuizAttempt, User, UserSession
from . import mailer

COOKIE = "nce_session"
SESSION_DAYS = 30
CODE_MINUTES, CODE_TRIES = 5, 5
PASSWORD_MINUTES = 10  # once the code is confirmed, the time to choose a new password, counted from when it was sent
RESEND_SECONDS, CODES_PER_DAY = 60, 5
LOCK_AFTER, LOCK_MINUTES = 8, 15
_COMMON = {"password", "password1", "password123", "12345678", "123456789", "1234567890", "qwertyui", "qwerty123", "iloveyou", "nepal123", "nepal1234", "kathmandu", "11111111", "00000000", "abcd1234"}
# verified against when the address is unknown, so that the answer takes as long either way
_DUMMY = hash_password(secrets.token_hex(8))


def now() -> datetime:
    return datetime.now(timezone.utc)


_EMAIL = re.compile(r"[a-z0-9_%+-]+(\.[a-z0-9_%+-]+)*@([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}")


def email_address(raw: str) -> str:
    """An address in one spelling, so that Sita@Example.com and sita@example.com are the same account."""
    e = raw.strip().lower()
    if len(e) > 254 or len(e.partition("@")[0]) > 64 or not _EMAIL.fullmatch(e):
        raise HTTPException(422, "bad_email")
    return e


def check_password(password: str, email: str) -> None:
    if len(password) < 8:
        raise HTTPException(422, "short_password")
    if password.lower() in _COMMON or password.lower() == email.partition("@")[0] or email in password.lower() or len(set(password)) < 4:
        raise HTTPException(422, "weak_password")


def _hash(value: str) -> str:
    if not settings.account_secret:
        raise HTTPException(503, "accounts_off")
    return hmac.new(settings.account_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


# ---- one-time codes

def send_code(db: Session, email: str, purpose: str) -> None:
    """At most one message a minute and five a day to an address, and a daily limit for the whole site."""
    key, t = _hash(email), now()
    db.execute(select(func.pg_advisory_xact_lock(int(key[:15], 16))))  # two requests at once must not both send
    day = select(OneTimeCode).where(OneTimeCode.created_at > t - timedelta(days=1))
    mine = db.scalars(day.where(OneTimeCode.email_key == key).order_by(OneTimeCode.created_at.desc())).all()
    if mine and (t - mine[0].created_at).total_seconds() < RESEND_SECONDS:
        raise HTTPException(429, "code_wait")
    if len(mine) >= CODES_PER_DAY or db.scalar(select(func.count()).select_from(day.subquery())) >= settings.email_daily_limit:
        raise HTTPException(429, "code_limit")
    known = db.scalar(select(User.id).where(User.email == email)) is not None
    if purpose == "register" and known:
        raise HTTPException(409, "email_taken")
    code = f"{secrets.randbelow(10**6):06d}"
    db.execute(update(OneTimeCode).where(OneTimeCode.email_key == key, OneTimeCode.used_at.is_(None)).values(used_at=t))  # only the newest works
    db.add(OneTimeCode(email_key=key, purpose=purpose, code_hash=_hash(f"{email}:{purpose}:{code}"), expires_at=t + timedelta(minutes=CODE_MINUTES), created_at=t))
    db.execute(delete(OneTimeCode).where(OneTimeCode.created_at < t - timedelta(days=2)))
    if purpose == "reset" and not known:
        db.commit()  # the same answer as for a known address, and a stranger gets no message
        return
    try:
        mailer.send(email, *mailer.code_message(code, CODE_MINUTES))
    except mailer.MailError as e:
        db.rollback()
        raise HTTPException(503, "email_failed") from e
    db.commit()


def _right_code(db: Session, email: str, purpose: str, code: str) -> OneTimeCode:
    """The row of a right code. A wrong try is counted even though the request fails."""
    row = db.scalar(select(OneTimeCode).where(OneTimeCode.email_key == _hash(email), OneTimeCode.purpose == purpose, OneTimeCode.used_at.is_(None))
                    .order_by(OneTimeCode.created_at.desc()).limit(1).with_for_update())
    if row is None or row.expires_at < now() or row.tries >= CODE_TRIES:
        db.rollback()
        raise HTTPException(400, "code_expired")
    if not hmac.compare_digest(row.code_hash, _hash(f"{email}:{purpose}:{to_ascii_digits(code).strip()}")):
        row.tries += 1
        db.commit()
        raise HTTPException(400, "code_wrong")
    return row


def use_code(db: Session, email: str, purpose: str, code: str) -> None:
    """Accept a code once."""
    _right_code(db, email, purpose, code).used_at = now()


def confirm_code(db: Session, email: str, code: str) -> None:
    """Tell the reader that the reset code is right before a new password is asked for. The code is not used up:
    it must be sent again with the password, so this step alone opens nothing."""
    row = _right_code(db, email, "reset", code)
    row.expires_at = max(row.expires_at, row.created_at + timedelta(minutes=PASSWORD_MINUTES))
    db.commit()


# ---- sessions

def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    key, t = secrets.token_urlsafe(32), now()
    db.execute(delete(UserSession).where(UserSession.expires_at < t))
    db.add(UserSession(key_hash=_hash(key), user_id=user.id, created_at=t, expires_at=t + timedelta(days=SESSION_DAYS)))
    user.last_login_at = t
    secure = settings.cookie_secure or request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, key, max_age=SESSION_DAYS * 86400, httponly=True, secure=secure, samesite="lax", path="/")


def current_user(db: Session, request: Request) -> User | None:
    key = request.cookies.get(COOKIE)
    if not key or not settings.account_secret:
        return None
    return db.scalar(select(User).join(UserSession, UserSession.user_id == User.id).where(UserSession.key_hash == _hash(key), UserSession.expires_at > now()))


def end_session(db: Session, request: Request, response: Response, everywhere: User | None = None) -> None:
    if everywhere:
        db.execute(delete(UserSession).where(UserSession.user_id == everywhere.id))
    elif key := request.cookies.get(COOKIE):
        db.execute(delete(UserSession).where(UserSession.key_hash == _hash(key)))
    response.delete_cookie(COOKIE, path="/")


def owner_id(db: Session, request: Request, client_id: str | None) -> str | None:
    """Whose progress and bookmarks a request may touch: the signed-in account, else the browser's random id.
    An account's id is never accepted from outside, so knowing one gives nothing."""
    if user := current_user(db, request):
        return user.id
    if client_id and db.get(User, client_id.lower()):
        raise HTTPException(403, "sign_in")
    return client_id


def move_to_account(db: Session, client_id: str | None, user: User) -> None:
    """What this browser saved before signing in now belongs to the account."""
    if not client_id or db.get(User, client_id.lower()):
        return
    db.execute(update(QuizAttempt).where(QuizAttempt.client_id == client_id).values(client_id=user.id))
    have = set(db.scalars(select(Bookmark.provision_id).where(Bookmark.client_id == user.id)))
    for b in db.scalars(select(Bookmark).where(Bookmark.client_id == client_id)).all():
        if b.provision_id not in have:
            db.add(Bookmark(client_id=user.id, provision_id=b.provision_id, created_at=b.created_at))
        db.delete(b)


# ---- the account itself

def register(db: Session, name: str, email: str, password: str, code: str) -> User:
    check_password(password, email)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "email_taken")
    use_code(db, email, "register", code)
    user = User(id=str(uuid.uuid4()), name=" ".join(name.split()), email=email, password_hash=hash_password(password), created_at=now())
    db.add(user)
    db.flush()
    return user


def login(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if user and user.locked_until and user.locked_until > now():
        db.rollback()
        raise HTTPException(429, "locked")
    ok = verify_password(password, user.password_hash if user else _DUMMY)
    if user and ok:
        user.failed_logins, user.locked_until = 0, None
        return user
    if user:
        user.failed_logins += 1
        if user.failed_logins >= LOCK_AFTER:
            user.failed_logins, user.locked_until = 0, now() + timedelta(minutes=LOCK_MINUTES)
    db.commit()
    raise HTTPException(401, "bad_login")


def reset_password(db: Session, email: str, code: str, password: str) -> User:
    check_password(password, email)
    use_code(db, email, "reset", code)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        db.commit()
        raise HTTPException(400, "code_wrong")
    user.password_hash, user.failed_logins, user.locked_until = hash_password(password), 0, None
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # whoever was signed in elsewhere is signed out
    return user


def remove(db: Session, user: User) -> None:
    for table in (QuizAttempt, Bookmark):
        db.execute(delete(table).where(table.client_id == user.id))
    db.execute(delete(OneTimeCode).where(OneTimeCode.email_key == _hash(user.email)))
    db.delete(user)  # sessions go with it
