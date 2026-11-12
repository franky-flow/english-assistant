from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_token
from app.db import as_utc, utcnow
from app.models import User, UserSession

COOKIE_NAME = "ea_session"


async def get_db(request: Request):
    async for s in request.app.state.db.session():
        yield s


DB = Annotated[AsyncSession, Depends(get_db)]


async def current_user(request: Request, db: DB) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == hash_token(token))
        )
    ).first()
    now = utcnow()
    if row is None or as_utc(row.UserSession.expires_at) <= now or not row.User.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    sess, user = row.UserSession, row.User
    # Sliding expiry, written at most once an hour to avoid a DB write per request.
    if now - as_utc(sess.last_seen_at) > timedelta(hours=1):
        sess.last_seen_at = now
        sess.expires_at = now + timedelta(days=request.app.state.settings.session_days)
        await db.commit()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def admin_user(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return user


AdminUser = Annotated[User, Depends(admin_user)]
