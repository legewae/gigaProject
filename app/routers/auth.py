"""
Роуты аутентификации: login, logout, register.
"""

import sqlite3

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.auth import verify_password, _create_session, _delete_session, get_current_user
from app.database import get_connection

router = APIRouter(tags=["auth"])


@router.get("/login")
async def login_form(request: Request):
    """Форма входа."""
    # Если уже авторизован — редирект на /pages
    current_user = await get_current_user(request)
    if not isinstance(current_user, RedirectResponse):
        return RedirectResponse(url="/pages")

    return request.app.state.templates.TemplateResponse(
        "login.html",
        {"request": request, "error": None},
    )


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    """
    Вход в систему.
    Проверяет учётные данные, создаёт сессию, устанавливает cookie.
    """
    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (username,),
        )
        user = cursor.fetchone()
    finally:
        connection.close()

    # Проверяем пароль (даже если пользователь не найден — чтобы не раскрывать факт существования)
    if user is None or not verify_password(password, user["password_hash"]):
        return request.app.state.templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Неверный логин или пароль"},
        )

    # Создаём сессию
    token = _create_session(user["id"])

    response = RedirectResponse(url="/pages", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400,  # 24 часа
    )
    return response


@router.post("/logout")
async def logout(request: Request):
    """Выход из системы. Удаляет сессию и cookie."""
    token = request.cookies.get("session_token")
    if token:
        _delete_session(token)

    response = RedirectResponse(url="/pages", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="session_token",
        value="",
        httponly=True,
        samesite="lax",
        max_age=0,  # Удаляем cookie
    )
    return response


@router.get("/register")
async def register_form(request: Request):
    """Форма регистрации нового пользователя (только для admin)."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Только admin может создавать пользователей",
        )

    return request.app.state.templates.TemplateResponse(
        "register.html",
        {"request": request, "error": None, "current_user": current_user},
    )


@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
):
    """
    Создаёт нового пользователя.
    Только admin может вызывать этот эндпоинт.
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Только admin может создавать пользователей",
        )

    if role not in ("admin", "editor", "reader"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Недопустимая роль",
        )

    from app.auth import hash_password

    connection = get_connection()
    try:
        connection.execute(
            """INSERT INTO users (username, password_hash, role, created_at)
               VALUES (?, ?, ?, ?)""",
            (
                username,
                hash_password(password),
                role,
                _now_iso(),
            ),
        )
        connection.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Пользователь с логином {username} уже существует",
        )
    finally:
        connection.close()

    return RedirectResponse(url="/users", status_code=status.HTTP_303_SEE_OTHER)


def _now_iso() -> str:
    """Возвращает текущее время в формате ISO 8601 (UTC)."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
