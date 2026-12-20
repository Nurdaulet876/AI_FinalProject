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
from fastapi.concurrency import run_in_threadpool
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_users import (
    BaseUserManager,
    FastAPIUsers,
    InvalidPasswordException,
    UUIDIDMixin,
    schemas,
)
from fastapi_users.authentication import AuthenticationBackend, CookieTransport, JWTStrategy
from fastapi_users.db import SQLAlchemyBaseUserTableUUID, SQLAlchemyUserDatabase
from pydantic import BaseModel
from sqlalchemy import event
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


def _secure_delete(connection, _record) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA secure_delete = ON")
    cursor.close()


@asynccontextmanager
async def database(app: FastAPI) -> AsyncIterator[None]:
    """Таблица пользователей лежит в том же файле SQLite, что и документы."""
    path = storage.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Без пула: соединение не привязывается к чужому циклу событий.
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}", poolclass=NullPool)
    # Как и в storage: удалённый email затирается, а не остаётся в файле базы.
    event.listen(engine.sync_engine, "connect", _secure_delete)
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


current_user = _users.current_user(active=True)


@router.get("/users/me", response_model=UserRead, tags=["auth"])
def me(user: User = Depends(current_user)):
    return user


class AccountDeletion(BaseModel):
    password: str


@router.delete("/account", status_code=204, tags=["auth"])
async def delete_account(
    confirmation: AccountDeletion,
    user: User = Depends(current_user),
    manager: UserManager = Depends(_user_manager),
):
    """Удаляет документы, чаты, индексы, настройки и самого пользователя. Нужен пароль."""
    form = OAuth2PasswordRequestForm(username=user.email, password=confirmation.password)
    if await manager.authenticate(form) is None:
        raise HTTPException(400, "Неверный пароль")
    # Сначала данные: если удаление пользователя сорвётся, его можно повторить.
    await run_in_threadpool(storage.delete_owner, str(user.id))
    await manager.delete(user)
    logger.info("account deleted")
    return await _backend.transport.get_logout_response()


def current_owner(user: User = Depends(_users.current_user(active=True))) -> str:
    """Чьи документы видит запрос. Без входа — 401."""
    return str(user.id)
