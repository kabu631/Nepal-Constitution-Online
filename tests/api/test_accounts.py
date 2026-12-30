"""Accounts, tested the way someone might try to break them. No message is sent."""
import logging
import re
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import settings

A, V = "/api/v1/account", "/api/v1"
PW = "Sagarmatha-8848"


@pytest.fixture(autouse=True)
def accounts_on(client, monkeypatch):
    from sqlalchemy import delete

    from backend.app.api import account
    from backend.app.core.db import SessionLocal
    from backend.app.models import OneTimeCode, User
    from backend.app.services import mailer
    monkeypatch.setattr(settings, "account_secret", "t" * 64)
    monkeypatch.setattr(settings, "email_provider", "test")
    monkeypatch.setattr(settings, "email_daily_limit", 200)
    for limit in (account.code_limit, account.sign_limit):
        monkeypatch.setattr(limit, "limit", lambda: 10_000)
    sent = []
    monkeypatch.setattr(mailer, "send", lambda email, subject, text: sent.append((email, re.search(r"\d{6}", text)[0])))
    with SessionLocal() as db:
        db.execute(delete(OneTimeCode))
        db.execute(delete(User))
        db.commit()
    yield sent


@pytest.fixture
def browser(client):
    """A separate browser, with its own cookies."""
    return lambda: TestClient(client.app)


def later(**k):
    """Let time pass for the codes already sent."""
    from sqlalchemy import update

    from backend.app.core.db import SessionLocal
    from backend.app.models import OneTimeCode
    with SessionLocal() as db:
        db.execute(update(OneTimeCode).values(created_at=OneTimeCode.created_at - timedelta(**k), expires_at=OneTimeCode.expires_at - timedelta(**k)))
        db.commit()


def join(b, sent, email="sita@example.com", **extra):
    assert b.post(f"{A}/code", json={"email": email, "purpose": "register"}).status_code == 202
    r = b.post(f"{A}/register", json={"name": "सीता Rai", "email": email, "password": PW, "code": sent[-1][1], **extra})
    assert r.status_code == 201, r.text
    return r


def test_register_sign_out_and_sign_in(browser, accounts_on):
    b = browser()
    r = join(b, accounts_on, " Sita@Example.COM ")
    assert r.json()["user"] == {"name": "सीता Rai", "email": "sita@example.com", "since": r.json()["user"]["since"]}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and r.headers["cache-control"] == "no-store"
    b.post(f"{A}/logout")
    assert b.get(f"{A}/me").json()["user"] is None
    assert b.post(f"{A}/login", json={"email": "SITA@example.com", "password": PW}).status_code == 200 and b.get(f"{A}/me").json()["user"]


def test_the_cookie_is_secure_behind_https(browser, accounts_on):
    b = browser()
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"})
    r = b.post(f"{A}/register", json={"name": "Ram", "email": "sita@example.com", "password": PW, "code": accounts_on[-1][1]}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_saved_progress_and_bookmarks_move_to_the_account(browser, accounts_on):
    b, me = browser(), str(uuid.uuid4())
    q = b.get(f"{V}/quizzes", params={"count": 2}).json()["questions"]
    b.post(f"{V}/quiz/submit", json={"client_id": me, "answers": [{"question_id": x["id"], "chosen": 0} for x in q]})
    b.post(f"{V}/bookmarks", json={"client_id": me, "provision_id": "a31"})
    join(b, accounts_on, client_id=me)
    second = browser()
    second.post(f"{A}/login", json={"email": "sita@example.com", "password": PW, "client_id": str(uuid.uuid4())})
    other = {"client_id": str(uuid.uuid4())}
    assert second.get(f"{V}/progress", params=other).json()["answered"] == 2
    assert [x["provision_id"] for x in second.get(f"{V}/bookmarks", params=other).json()] == ["a31"]
    assert browser().get(f"{V}/progress", params={"client_id": me}).json()["answered"] == 0, "nothing is left behind for the next user of the browser"


def test_an_account_cannot_be_read_or_changed_by_its_id(browser, accounts_on):
    from sqlalchemy import select

    from backend.app.core.db import SessionLocal
    from backend.app.models import User
    join(browser(), accounts_on)
    with SessionLocal() as db:
        uid = db.scalar(select(User.id))
    stranger = browser()
    for i in (uid, uid.upper()):
        assert stranger.get(f"{V}/progress", params={"client_id": i}).status_code == 403
        assert stranger.get(f"{V}/bookmarks", params={"client_id": i}).status_code == 403
        assert stranger.get(f"{V}/quizzes", params={"client_id": i}).status_code == 403
        assert stranger.post(f"{V}/bookmarks", json={"client_id": i, "provision_id": "a1"}).status_code == 403
        assert stranger.request("DELETE", f"{V}/bookmarks", json={"client_id": i, "provision_id": "a1"}).status_code == 403
    thief = browser()
    join(thief, accounts_on, "thief@example.com", client_id=uid)  # claiming somebody's id while registering moves nothing
    assert thief.get(f"{V}/progress", params={"client_id": str(uuid.uuid4())}).status_code == 200


def test_a_code_works_once_and_cannot_be_guessed(browser, accounts_on):
    b = browser()
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"})
    code = accounts_on[-1][1]
    body = {"name": "Hari", "email": "sita@example.com", "password": PW}
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    assert [b.post(f"{A}/register", json={**body, "code": wrong}).json()["detail"] for _ in range(5)] == ["code_wrong"] * 5
    assert b.post(f"{A}/register", json={**body, "code": code}).json()["detail"] == "code_expired", "five tries end the code, even for the right one"
    later(minutes=2)
    join(b, accounts_on)
    later(minutes=2)
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "reset"})
    code = accounts_on[-1][1]
    assert b.post(f"{A}/reset", json={"email": "sita@example.com", "code": code, "password": "Another-pass-1"}).status_code == 200
    assert b.post(f"{A}/reset", json={"email": "sita@example.com", "code": code, "password": "Third-pass-123"}).status_code == 400


def test_a_code_expires_and_belongs_to_one_address_and_purpose(browser, accounts_on):
    b = browser()
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"})
    code = accounts_on[-1][1]
    assert b.post(f"{A}/register", json={"name": "Hari", "email": "hari@example.com", "password": PW, "code": code}).status_code == 400
    assert b.post(f"{A}/reset", json={"email": "sita@example.com", "password": PW, "code": code}).status_code == 400
    later(minutes=6)
    assert b.post(f"{A}/register", json={"name": "Hari", "email": "sita@example.com", "password": PW, "code": code}).json()["detail"] == "code_expired"


def test_forgotten_password(browser, accounts_on):
    old, b = browser(), browser()
    join(old, accounts_on)
    later(minutes=2)
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "reset"})
    assert b.post(f"{A}/reset", json={"email": "sita@example.com", "code": accounts_on[-1][1], "password": "New-password-77"}).status_code == 200
    assert old.get(f"{A}/me").json()["user"] is None, "a reset signs every other device out"
    assert browser().post(f"{A}/login", json={"email": "sita@example.com", "password": PW}).status_code == 401
    assert browser().post(f"{A}/login", json={"email": "sita@example.com", "password": "New-password-77"}).status_code == 200


def test_the_reset_code_is_confirmed_before_the_password(browser, accounts_on):
    b, email = browser(), "sita@example.com"
    join(b, accounts_on)
    b.post(f"{A}/logout")
    later(minutes=2)
    b.post(f"{A}/code", json={"email": email, "purpose": "reset"})
    code = accounts_on[-1][1]
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    check = lambda c, p=email: b.post(f"{A}/check-code", json={"email": p, "code": c})
    assert check(wrong).json()["detail"] == "code_wrong"
    assert check(code).status_code == 200 and b.get(f"{A}/me").json()["user"] is None, "confirming signs nobody in"
    later(minutes=7)  # choosing a password may take longer than the code itself lasts
    assert b.post(f"{A}/reset", json={"email": email, "code": wrong, "password": "New-password-77"}).status_code == 400
    assert b.post(f"{A}/reset", json={"email": email, "code": code, "password": "New-password-77"}).status_code == 200
    assert check(code).json()["detail"] == "code_expired", "used up"


def test_confirming_cannot_be_used_to_guess_or_to_keep_a_code_alive(browser, accounts_on):
    b, email = browser(), "sita@example.com"
    join(b, accounts_on)
    later(minutes=2)
    b.post(f"{A}/code", json={"email": email, "purpose": "reset"})
    code = accounts_on[-1][1]
    check = lambda c: b.post(f"{A}/check-code", json={"email": email, "code": c})
    for _ in range(3):
        assert check(code).status_code == 200
        later(minutes=3)
    later(minutes=2)
    assert check(code).json()["detail"] == "code_expired"
    b.post(f"{A}/code", json={"email": email, "purpose": "reset"})
    code = accounts_on[-1][1]
    for _ in range(5):
        check(f"{(int(code) + 1) % 10**6:06d}")
    assert check(code).json()["detail"] == "code_expired"


def test_reset_does_not_tell_whether_an_address_is_registered(browser, accounts_on):
    join(browser(), accounts_on)
    later(minutes=2)
    n = len(accounts_on)
    a = browser().post(f"{A}/code", json={"email": "sita@example.com", "purpose": "reset"})
    b = browser().post(f"{A}/code", json={"email": "nobody@example.com", "purpose": "reset"})
    assert (a.status_code, a.json()) == (b.status_code, b.json()) and len(accounts_on) == n + 1, "and a stranger gets no message"


def test_messages_are_limited(browser, accounts_on, monkeypatch):
    b = browser()
    ask = lambda p="sita@example.com": b.post(f"{A}/code", json={"email": p, "purpose": "register"})
    assert ask().status_code == 202 and ask().json()["detail"] == "code_wait"
    for _ in range(4):
        later(minutes=2)
        assert ask().status_code == 202
    later(minutes=2)
    assert ask().json()["detail"] == "code_limit"
    monkeypatch.setattr(settings, "email_daily_limit", len(accounts_on))
    assert ask("gita@example.com").json()["detail"] == "code_limit"


def test_password_guessing_is_slowed_and_gives_nothing_away(browser, accounts_on):
    join(browser(), accounts_on)
    b = browser()
    unknown = b.post(f"{A}/login", json={"email": "nobody@example.com", "password": "x" * 9})
    tries = [b.post(f"{A}/login", json={"email": "sita@example.com", "password": f"wrong-{i}"}) for i in range(8)]
    assert {(r.status_code, r.json()["detail"]) for r in [unknown, *tries]} == {(401, "bad_login")}
    assert b.post(f"{A}/login", json={"email": "sita@example.com", "password": PW}).json()["detail"] == "locked"


@pytest.mark.parametrize("email", ["sita.example.com", "sita@example", "sita@@example.com", "a b@example.com", "sita@example.com\nBcc: x@example.com", "sita..r@example.com", "x" * 65 + "@example.com", "9841000001"])
def test_what_is_not_an_address(browser, email):
    assert browser().post(f"{A}/code", json={"email": email, "purpose": "register"}).status_code == 422


@pytest.mark.parametrize("password", ["short", "12345678", "password123", "Sita@example.com", "aaaaaaaaaa"])
def test_weak_passwords(browser, accounts_on, password):
    b = browser()
    b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"})
    assert b.post(f"{A}/register", json={"name": "Hari", "email": "sita@example.com", "password": password, "code": accounts_on[-1][1]}).status_code == 422


def test_change_password_and_delete_the_account(browser, accounts_on):
    from sqlalchemy import func, select

    from backend.app.core.db import SessionLocal
    from backend.app.models import Bookmark, User, UserSession
    b, elsewhere = browser(), browser()
    join(b, accounts_on)
    elsewhere.post(f"{A}/login", json={"email": "sita@example.com", "password": PW})
    assert b.post(f"{A}/password", json={"old": "nope", "new": "Changed-pass-9"}).status_code == 400
    assert b.post(f"{A}/password", json={"old": PW, "new": "Changed-pass-9"}).status_code == 200
    assert b.get(f"{A}/me").json()["user"] and elsewhere.get(f"{A}/me").json()["user"] is None
    b.post(f"{V}/bookmarks", json={"client_id": str(uuid.uuid4()), "provision_id": "a1"})
    with SessionLocal() as db:
        uid = db.scalar(select(User.id))
    assert b.post(f"{A}/delete", json={"password": "wrong"}).status_code == 400
    assert b.post(f"{A}/delete", json={"password": "Changed-pass-9"}).status_code == 200
    with SessionLocal() as db:
        assert [db.scalar(select(func.count()).select_from(t)) for t in (User, UserSession)] == [0, 0]
        assert not db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.client_id == uid))


def test_secrets_are_not_stored_or_logged(browser, accounts_on, caplog):
    from sqlalchemy import select

    from backend.app.core.db import SessionLocal
    from backend.app.models import OneTimeCode, User, UserSession
    b = browser()
    with caplog.at_level(logging.DEBUG):
        join(b, accounts_on)
    code, key = accounts_on[-1][1], b.cookies["nce_session"]
    with SessionLocal() as db:
        rows = [str({c.name: getattr(r, c.name) for c in r.__table__.columns}) for t in (User, UserSession, OneTimeCode) for r in db.scalars(select(t))]
    assert not [s for s in (PW, key) if any(s in r for r in rows)]
    assert not any(code in r or "sita@example.com" in r for r in rows if "code_hash" in r)
    assert not [s for s in (PW, key, code, "sita@example.com") if s in caplog.text]


def test_nothing_works_without_a_secret_but_reading_does(browser, monkeypatch):
    monkeypatch.setattr(settings, "account_secret", "")
    b = browser()
    assert b.get(f"{A}/config").json()["email"] == "off" and b.get(f"{A}/me").json()["user"] is None
    assert b.post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"}).status_code == 503
    assert b.get(f"{V}/progress", params={"client_id": str(uuid.uuid4())}).status_code == 200


class Server:
    """Stands in for a mail server and notes what was done, in order."""
    log, fail = [], ""

    def __init__(self, host, port, **k):
        self.log.append(("open", type(self).__name__, host, port))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def starttls(self, context):
        import smtplib
        assert context.check_hostname and context.verify_mode.name == "CERT_REQUIRED"
        if self.fail == "tls":
            raise smtplib.SMTPNotSupportedError("no tls")
        self.log.append(("tls",))

    def login(self, user, password):
        import smtplib
        if self.fail == "login":
            raise smtplib.SMTPAuthenticationError(535, b"no")
        self.log.append(("login", user, password))

    def send_message(self, m):
        self.log.append(("send", m))


class ServerSSL(Server):
    pass


def test_mail_is_sent_only_over_an_encrypted_connection(monkeypatch, caplog):
    import importlib
    import smtplib

    from backend.app.services import mailer
    mailer = importlib.reload(mailer)
    monkeypatch.setattr(smtplib, "SMTP", Server)
    monkeypatch.setattr(smtplib, "SMTP_SSL", ServerSSL)
    monkeypatch.setattr(Server, "log", [])
    for k, v in {"email_provider": "smtp", "smtp_host": "smtp.gmail.com", "smtp_port": 587, "smtp_user": "site@gmail.com", "smtp_password": "abcd efgh ijkl mnop", "email_from": ""}.items():
        monkeypatch.setattr(settings, k, v)
    mailer.send("sita@example.com", *mailer.code_message("123456", 5))
    assert [x[0] for x in Server.log] == ["open", "tls", "login", "send"] and Server.log[2][2] == "abcdefghijklmnop"
    m = Server.log[-1][1]
    assert m["To"] == "sita@example.com" and "site@gmail.com" in m["From"] and "123456" not in m["Subject"]
    assert m.get_content().startswith("123456") and "५ मिनेट" in m.get_content()
    Server.log.clear()
    monkeypatch.setattr(settings, "smtp_port", 465)
    mailer.send("sita@example.com", "s", "t")
    assert Server.log[0][1] == "ServerSSL"
    monkeypatch.setattr(settings, "smtp_port", 587)
    for fault in ("tls", "login"):
        Server.log.clear()
        monkeypatch.setattr(Server, "fail", fault)
        with pytest.raises(mailer.MailError):
            mailer.send("sita@example.com", "s", "654321")
        assert not [x for x in Server.log if x[0] == "send" or (fault == "tls" and x[0] == "login")]
    assert "sita@example.com" not in caplog.text and "654321" not in caplog.text and "abcd" not in caplog.text


def test_a_code_that_could_not_be_sent_does_not_count(browser, accounts_on, monkeypatch):
    from backend.app.services import accounts, mailer

    def fail(*a):
        raise accounts.mailer.MailError("down")
    working = mailer.send
    monkeypatch.setattr(accounts.mailer, "send", fail)
    ask = lambda: browser().post(f"{A}/code", json={"email": "sita@example.com", "purpose": "register"})
    assert ask().json()["detail"] == "email_failed"
    monkeypatch.setattr(accounts.mailer, "send", working)
    assert ask().status_code == 202, "the reader may try again at once"
