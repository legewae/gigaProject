"""
Админское управление пользователями: список, смена роли, удаление.
"""

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.auth import get_current_user
from app.database import get_connection


router = APIRouter(prefix="/users", tags=["users"])

VALID_ROLES = ("admin", "editor", "reader")


async def _require_admin(request: Request):
    """
    Возвращает текущего пользователя, если он admin.
    Иначе — RedirectResponse на /login или HTTPException(403).
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Только admin может управлять пользователями",
        )

    return current_user


@router.get("")
async def list_users(request: Request):
    """Список пользователей: admin, editor, reader; внутри роли — по логину."""
    current_user = await _require_admin(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    connection = get_connection()
    try:
        rows = connection.execute(
            """SELECT id, username, role, created_at
               FROM users
               ORDER BY CASE role
                            WHEN 'admin' THEN 0
                            WHEN 'editor' THEN 1
                            WHEN 'reader' THEN 2
                            ELSE 3
                        END,
                        username COLLATE NOCASE ASC"""
        ).fetchall()
        users = [dict(row) for row in rows]
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        "users.html",
        {"request": request, "users": users, "current_user": current_user},
    )


@router.post("/{user_id}/role")
async def update_user_role(
    request: Request,
    user_id: int,
    role: str = Form(...),
):
    """Меняет роль пользователя. Свою роль менять нельзя."""
    current_user = await _require_admin(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Недопустимая роль",
        )

    if user_id == current_user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя менять собственную роль",
        )

    connection = get_connection()
    try:
        existing = connection.execute(
            "SELECT id FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Пользователь не найден",
            )

        connection.execute(
            "UPDATE users SET role = ? WHERE id = ?", (role, user_id)
        )
        connection.commit()
    finally:
        connection.close()

    return RedirectResponse(url="/users", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{user_id}/delete")
async def delete_user(request: Request, user_id: int):
    """Удаляет пользователя и его сессии. Себя удалить нельзя."""
    current_user = await _require_admin(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if user_id == current_user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя удалить самого себя",
        )

    connection = get_connection()
    try:
        # FK sessions.user_id не имеет ON DELETE CASCADE — чистим сессии сами
        connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        cursor = connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
        deleted = cursor.rowcount > 0
    finally:
        connection.close()

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Пользователь не найден",
        )

    return RedirectResponse(url="/users", status_code=status.HTTP_303_SEE_OTHER)
