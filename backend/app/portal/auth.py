"""Who is asking. Sessions live in the database, so signing out or suspending a bank works on the very next click."""

import asyncio
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.clock import real_now
from app.db.session import new_session
from app.db.tables import BankAccess, LoginSession, User
from app.portal.shapes import Me, SignIn, SignUp

COOKIE = "golden_hour_session"
LASTS = timedelta(hours=24)

router = APIRouter(prefix="/auth")
_passwords = PasswordHash.recommended()
_NOBODY = _passwords.hash(token_urlsafe())  # checked for an unknown email, so that it takes just as long


async def hash_password(password: str) -> str:
    """Slow on purpose, so it must not hold up the city's events."""
    return await asyncio.to_thread(_passwords.hash, password)


def _fingerprint(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _me(user: User, bank: BankAccess | None) -> Me:
    return Me.model_validate(
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "bank": user.bank,
            "bank_status": bank.status if bank else None,
        }
    )


# --- Who may pass: use these in the routes ----------------------------------------


async def signed_in(request: Request) -> Me:
    """Also lets a waiting or suspended officer through, because the page shows them their status."""
    token = request.cookies.get(COOKIE)
    question = (
        select(User, BankAccess)
        .join(LoginSession, LoginSession.user_id == User.id)
        .outerjoin(BankAccess, BankAccess.id == User.bank)
        .where(LoginSession.token_hash == _fingerprint(token or ""), LoginSession.expires_at > real_now())
    )
    async with new_session() as session:
        found = (await session.execute(question)).first() if token else None
    if found is None:
        raise HTTPException(401, "Please sign in.")
    return _me(found[0], found[1])


def reader(me: Annotated[Me, Depends(signed_in)]) -> Me:
    if not me.is_admin and me.bank_status != "APPROVED":
        raise HTTPException(403, "Your bank has no access at the moment.")
    return me


def admin(me: Annotated[Me, Depends(signed_in)]) -> Me:
    if not me.is_admin:
        raise HTTPException(403, "Only an admin may see this.")
    return me


def officer(me: Annotated[Me, Depends(reader)]) -> Me:
    if me.bank is None:
        raise HTTPException(403, "Only a bank's officer can do this.")
    return me


Reader = Annotated[Me, Depends(reader)]
Admin = Annotated[Me, Depends(admin)]
BankOfficer = Annotated[Me, Depends(officer)]

# --- Routes -------------------------------------------------------------------------


def _open_session(session: AsyncSession, user: User, request: Request, response: Response) -> None:
    token = token_urlsafe(32)
    session.add(LoginSession(token_hash=_fingerprint(token), user_id=user.id, expires_at=real_now() + LASTS))
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=int(LASTS.total_seconds()), httponly=True, samesite="lax", secure=https)


@router.get("/me")
async def who_am_i(me: Annotated[Me, Depends(signed_in)]) -> Me:
    return me


@router.post("/sign-in")
async def sign_in(form: SignIn, request: Request, response: Response) -> Me:
    async with new_session() as session, session.begin():
        user = await session.scalar(select(User).where(User.email == form.email))
        right = await asyncio.to_thread(_passwords.verify, form.password, user.password_hash if user else _NOBODY)
        if user is None or not right:
            raise HTTPException(401, "The email or password is wrong.")
        await session.execute(delete(LoginSession).where(LoginSession.expires_at <= real_now()))
        _open_session(session, user, request, response)
        return _me(user, await session.get(BankAccess, user.bank) if user.bank else None)


@router.post("/sign-up", status_code=201)
async def sign_up(form: SignUp, request: Request, response: Response) -> Me:
    """The first officer of a bank. Nobody else can join that bank here, or they would get in without approval."""
    password_hash = await hash_password(form.password)
    async with new_session() as session, session.begin():
        bank = await session.get(BankAccess, form.bank.value, with_for_update=True)
        if bank is None:
            raise HTTPException(503, "The portal is not set up yet.")
        if bank.status != "NOT_SIGNED_UP":
            raise HTTPException(409, f"{bank.name} already has an account. Ask its officer.")
        if await session.scalar(select(User.id).where(User.email == form.email)):
            raise HTTPException(409, "This email already has an account.")
        user = User(email=form.email, name=form.name, password_hash=password_hash, role="OFFICER", bank=bank.id)
        bank.status = "WAITING"
        session.add(user)
        await session.flush()
        _open_session(session, user, request, response)
        return _me(user, bank)


@router.post("/sign-out", status_code=204)
async def sign_out(request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        async with new_session() as session, session.begin():
            await session.execute(delete(LoginSession).where(LoginSession.token_hash == _fingerprint(token)))
    response.delete_cookie(COOKIE)
