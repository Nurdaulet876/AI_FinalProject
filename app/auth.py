"""Аккаунты: регистрация и вход на FastAPI Users, сессия в httpOnly-cookie.

Хэширование паролей (Argon2) и подпись сессии (JWT) делает библиотека, своей
криптографии здесь нет. На сервере из данных пользователя только email и хэш
пароля; ни то, ни другое не пишется в логи.
"""

import logging
import os
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cache

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi_users import (
    BaseUserManager,
    FastAPIUsers,
    InvalidPasswordException,
    UUIDIDMixin,
    schemas,
)
from fastapi_users.authentication import AuthenticationBackend, CookieTransport, JWTStrategy
from fastapi_users.db import SQLAlchemyBaseUserTableUUID, SQLAlchemyUserDatabase
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app import config, storage

# Настройки cookie читаются при импорте модуля, поэтому .env нужен уже здесь.
load_dotenv(encoding="utf-8-sig")

MIN_PASSWORD_CHARS = 8

logger = logging.getLogger("smartdocument")
# На уровне DEBUG aiosqlite печатает параметры запросов: email и хэш пароля.
logging.getLogger("aiosqlite").setLevel(logging.INFO)


class Base(DeclarativeBase):
    pass


class User(SQLAlchemyBaseUserTableUUID, Base):
    pass


class UserRead(schemas.BaseUser[uuid.UUID]):
    pass


class UserCreate(schemas.BaseUserCreate):
    pass


@cache
def _temporary_secret() -> str:
    logger.warning("AUTH_SECRET не задан: временный секрет, входы сбросятся при перезапуске")
    return secrets.token_urlsafe(32)


def session_secret() -> str:
    return os.environ.get("AUTH_SECRET") or _temporary_secret()


@asynccontextmanager
async def database(app: FastAPI) -> AsyncIterator[None]:
    """Таблица пользователей лежит в том же файле SQLite, что и документы."""
    path = storage.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Без пула: соединение не привязывается к чужому циклу событий.
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}", poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        app.state.users = async_sessionmaker(engine, expire_on_commit=False)
        yield
    finally:
        await engine.dispose()


async def _session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.users() as session:
        yield session


async def _user_db(session: AsyncSession = Depends(_session)):
    yield SQLAlchemyUserDatabase(session, User)


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    # Сброс пароля и подтверждение email не подключены (нет отправки почты),
    # но библиотеке эти атрибуты нужны.
    @property
    def reset_password_token_secret(self) -> str:
        return session_secret()

    @property
    def verification_token_secret(self) -> str:
        return session_secret()

    async def validate_password(self, password: str, user) -> None:
        if len(password) < MIN_PASSWORD_CHARS:
            raise InvalidPasswordException(f"Пароль короче {MIN_PASSWORD_CHARS} символов")
        if password.lower() == user.email.lower():
            raise InvalidPasswordException("Пароль не должен совпадать с email")


async def _user_manager(user_db: SQLAlchemyUserDatabase = Depends(_user_db)):
    yield UserManager(user_db)


def _strategy() -> JWTStrategy:
    return JWTStrategy(secret=session_secret(), lifetime_seconds=config.SESSION_HOURS * 3600)


_backend = AuthenticationBackend(
    name="cookie",
    transport=CookieTransport(
        cookie_name="sd_session",
        cookie_max_age=config.SESSION_HOURS * 3600,
        cookie_httponly=True,
        cookie_samesite="lax",
        cookie_secure=config.cookie_secure(),
    ),
    get_strategy=_strategy,
)
_users = FastAPIUsers[User, uuid.UUID](_user_manager, [_backend])

router = APIRouter()
router.include_router(_users.get_auth_router(_backend), prefix="/auth", tags=["auth"])
# Регистрация игнорирует is_superuser и другие служебные поля из запроса.
router.include_router(
    _users.get_register_router(UserRead, UserCreate), prefix="/auth", tags=["auth"]
)


@router.get("/users/me", response_model=UserRead, tags=["auth"])
def me(user: User = Depends(_users.current_user(active=True))):
    return user


def current_owner(
    user: User | None = Depends(_users.current_user(active=True, optional=True)),
) -> str:
    """Чьи документы видит запрос. 401, если вход обязателен, а пользователя нет."""
    if not config.auth_required():
        return storage.LOCAL_OWNER
    if user is None:
        raise HTTPException(401, "Нужно войти")
    return str(user.id)
