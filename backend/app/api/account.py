"""Sign-up, sign-in, password reset by one-time code, and the reader's own account."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.db import get_db
from ..core.security import RateLimit, general_limit, verify_password
from ..models import User
from ..services import accounts, mailer

DB = Annotated[Session, Depends(get_db)]
code_limit = RateLimit(lambda: 4)
sign_limit = RateLimit(lambda: 10)


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/v1/account", dependencies=[Depends(general_limit), Depends(_private)], tags=["account"])
Email = Annotated[str, Field(min_length=6, max_length=260)]
Password = Annotated[str, Field(min_length=1, max_length=128)]
Code = Annotated[str, Field(min_length=6, max_length=8)]
ClientId = Annotated[str | None, Field(pattern=r"^[0-9a-fA-F-]{36}$")]


class CodeRequest(BaseModel):
    email: Email
    purpose: Literal["register", "reset"]


class Name(BaseModel):
    name: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def real_letters(cls, v: str) -> str:
        if sum(c.isalpha() for c in v) < 2 or any(c in "<>{}[]\\/@#$%^*=|" or ord(c) < 32 for c in v):
            raise ValueError("bad_name")
        return v


class Register(Name):
    email: Email
    password: Password
    code: Code
    client_id: ClientId = None


class Login(BaseModel):
    email: Email
    password: Password
    client_id: ClientId = None


class Reset(BaseModel):
    email: Email
    password: Password
    code: Code


class CheckCode(BaseModel):
    email: Email
    code: Code


class ChangePassword(BaseModel):
    old: Password
    new: Password


class Confirm(BaseModel):
    password: Password


def signed_in(request: Request, db: DB) -> User:
    if user := accounts.current_user(db, request):
        return user
    raise HTTPException(401, "sign_in")


Me = Annotated[User, Depends(signed_in)]


def _me(u: User) -> dict:
    return {"name": u.name, "email": u.email, "since": u.created_at.date().isoformat()}


@router.get("/config")
def config():
    return {"email": mailer.mode() if settings.account_secret else "off", "code_minutes": accounts.CODE_MINUTES, "resend_seconds": accounts.RESEND_SECONDS}


@router.get("/me")
def me(request: Request, db: DB):
    user = accounts.current_user(db, request)
    return {"user": _me(user) if user else None}


@router.post("/code", status_code=202, dependencies=[Depends(code_limit)])
def code(body: CodeRequest, db: DB):
    accounts.send_code(db, accounts.email_address(body.email), body.purpose)
    return {"ok": True}


@router.post("/register", status_code=201, dependencies=[Depends(sign_limit)])
def register(body: Register, request: Request, response: Response, db: DB):
    user = accounts.register(db, body.name, accounts.email_address(body.email), body.password, body.code)
    accounts.move_to_account(db, body.client_id, user)
    accounts.start_session(db, user, request, response)
    db.commit()
    return {"user": _me(user)}


@router.post("/login", dependencies=[Depends(sign_limit)])
def login(body: Login, request: Request, response: Response, db: DB):
    user = accounts.login(db, accounts.email_address(body.email), body.password)
    accounts.move_to_account(db, body.client_id, user)
    accounts.start_session(db, user, request, response)
    db.commit()
    return {"user": _me(user)}


@router.post("/check-code", dependencies=[Depends(sign_limit)])
def check_code(body: CheckCode, db: DB):
    accounts.confirm_code(db, accounts.email_address(body.email), body.code)
    return {"ok": True}


@router.post("/reset", dependencies=[Depends(sign_limit)])
def reset(body: Reset, request: Request, response: Response, db: DB):
    user = accounts.reset_password(db, accounts.email_address(body.email), body.code, body.password)
    accounts.start_session(db, user, request, response)
    db.commit()
    return {"user": _me(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: DB):
    accounts.end_session(db, request, response)
    db.commit()
    return {"ok": True}


@router.put("/me")
def rename(body: Name, user: Me, db: DB):
    user.name = " ".join(body.name.split())
    db.commit()
    return {"user": _me(user)}


@router.post("/password", dependencies=[Depends(sign_limit)])
def change_password(body: ChangePassword, user: Me, request: Request, response: Response, db: DB):
    if not verify_password(body.old, user.password_hash):
        raise HTTPException(400, "bad_password")
    accounts.check_password(body.new, user.email)
    user.password_hash = accounts.hash_password(body.new)
    accounts.end_session(db, request, response, everywhere=user)
    accounts.start_session(db, user, request, response)
    db.commit()
    return {"ok": True}


@router.post("/delete", dependencies=[Depends(sign_limit)])
def delete_account(body: Confirm, user: Me, request: Request, response: Response, db: DB):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "bad_password")
    accounts.end_session(db, request, response, everywhere=user)
    accounts.remove(db, user)
    db.commit()
    return {"ok": True}
