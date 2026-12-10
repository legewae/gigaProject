"""
Модуль аутентификации и авторизации.
Хэширование паролей, управление сессиями, зависимости FastAPI.
"""

import sqlite3
import secrets
from datetime import datetime, timezone, timedelta
from functools import wraps
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request, HTTPException, status
from fastapi.responses import RedirectResponse

from app.database import get_connection

# Инициализируем PasswordHasher один раз при импорте
_ph = PasswordHasher()


def hash_password(password: str) -> str:
    """
    Хэширует пароль через argon2.
    Возвращает строку хэша.
    """
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """
    Проверяет пароль против хэша.
    Возвращает True, если пароль верен, False — в противном случае.
    """
    try:
        _ph.verify(password_hash, password)
        return True
    except VerifyMismatchError:
        return False


def create_session_token() -> str:
    """
    Генерирует случайный токен сессии.
    Использует secrets.token_urlsafe для криптографической стойкости.
    """
    return secrets.token_urlsafe(32)


def _create_session(user_id: int) -> str:
    """
    Создаёт запись сессии в БД.
    Возвращает токен сессии.
    """
    connection = get_connection()
    try:
        token = create_session_token()
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
        connection.execute(
            """INSERT INTO sessions (user_id, token, expires_at, created_at)
               VALUES (?, ?, ?, ?)""",
            (user_id, token, expires_at, datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()
        return token
    finally:
        connection.close()


def _get_user_from_session(token: str) -> Optional[dict]:
    """
    Извлекает информацию о пользователе из токена сессии.
    Возвращает dict с user_id, username, role или None.
    """
    connection = get_connection()
    try:
        cursor = connection.execute(
            """SELECT u.id, u.username, u.role
               FROM sessions s
               JOIN users u ON s.user_id = u.id
               WHERE s.token = ? AND s.expires_at > ?""",
            (token, datetime.now(timezone.utc).isoformat()),
        )
        row = cursor.fetchone()
        if row:
            return {"user_id": row["id"], "username": row["username"], "role": row["role"]}
        return None
    finally:
        connection.close()


def _delete_session(token: str) -> None:
    """Удаляет сессию из БД по токену."""
    connection = get_connection()
    try:
        connection.execute("DELETE FROM sessions WHERE token = ?", (token,))
        connection.commit()
    finally:
        connection.close()


def _delete_user_sessions(connection: sqlite3.Connection, user_id: int) -> None:
    """Удаляет все сессии пользователя."""
    connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    connection.commit()


async def get_current_user(request: Request) -> dict:
    """
    Зависимость FastAPI для браузерных роутов.
    1. Извлекает session_token из cookie.
    2. Ищет сессию в БД (не истекшую).
    3. Возвращает dict с user_id, username, role.
    4. Если нет сессии или она истекла — RedirectResponse('/login').
    """
    token = request.cookies.get("session_token")
    if not token:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    user = _get_user_from_session(token)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    return user


async def require_role(*roles: str):
    """
    Фабрика зависимости FastAPI.
    Проверяет, что роль текущего пользователя в списке разрешённых.
    Если нет — HTTPException(403).
    """
    async def _checker(request: Request, current_user: dict = None):
        # Сначала получаем текущего пользователя
        if current_user is None:
            current_user = await get_current_user(request)
            # Если это RedirectResponse — возвращаем его
            if isinstance(current_user, RedirectResponse):
                return current_user

        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Недостаточно прав для выполнения этого действия",
            )
        return current_user
    return _checker
