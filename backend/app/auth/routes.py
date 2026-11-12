from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.auth.deps import COOKIE_NAME, DB, CurrentUser
from app.auth.security import hash_password, hash_token, needs_rehash, new_session_token, verify_password
from app.db import utcnow
from app.models import CEFR, ExplainLang, Mode, User, UserSession

router = APIRouter()


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool
    cefr_level: CEFR
    explain_lang: ExplainLang
    default_mode: Mode
    auto_cloze: bool
    cloud_allowed: bool
    cloud_daily_limit: int

    model_config = {"from_attributes": True}


class SettingsIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    cefr_level: CEFR | None = None
    explain_lang: ExplainLang | None = None
    default_mode: Mode | None = None
    auto_cloze: bool | None = None


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


def _client_ip(request: Request) -> str:
    # Behind two nginx hops; the web container sets X-Real-IP from the host proxy's value.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "?")


def _set_cookie(request: Request, response: Response, token: str) -> None:
    s = request.app.state.settings
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=s.session_days * 86400,
        path=s.base_path.rstrip("/") + "/",
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
    )


@router.post("/auth/login", response_model=UserOut)
async def login(body: LoginIn, request: Request, response: Response, db: DB):
    limiter = request.app.state.login_limiter
    username = body.username.strip().lower()
    keys = (f"user:{username}", f"ip:{_client_ip(request)}")
    if wait := limiter.retry_after(*keys):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts", headers={"Retry-After": str(wait)}
        )

    user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    if not verify_password(user.password_hash if user else None, body.password) or not user.is_active:
        limiter.failure(*keys)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    limiter.success(*keys)

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    token, token_hash = new_session_token()
    now = utcnow()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(days=request.app.state.settings.session_days),
            created_at=now,
            last_seen_at=now,
            user_agent=(request.headers.get("user-agent") or "")[:255],
        )
    )
    await db.commit()
    _set_cookie(request, response, token)
    return user


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response, db: DB):
    if token := request.cookies.get(COOKIE_NAME):
        await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(COOKIE_NAME, path=request.app.state.settings.base_path.rstrip("/") + "/")


@router.get("/auth/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user


@router.patch("/me/settings", response_model=UserOut)
async def update_settings(body: SettingsIn, user: CurrentUser, db: DB):
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.add(user)
    await db.commit()
    return user


@router.post("/me/password", status_code=204)
async def change_password(body: PasswordIn, request: Request, user: CurrentUser, db: DB):
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    db.add(user)
    # Log out other devices; keep the current session.
    current = hash_token(request.cookies.get(COOKIE_NAME, ""))
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.token_hash != current))
    await db.commit()
