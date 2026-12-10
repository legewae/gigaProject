"""Тесты админского управления пользователями."""

import pytest
from httpx import AsyncClient

from app.database import get_connection


def _get_user(username: str):
    """Возвращает пользователя из БД или None."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT id, username, role FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    finally:
        connection.close()
    return dict(row) if row else None


async def _create_user(client: AsyncClient, username: str, role: str = "reader"):
    """Создаёт пользователя через админский /register."""
    response = await client.post("/register", data={
        "username": username,
        "password": "password123",
        "role": role,
    })
    assert response.status_code == 200  # follow_redirects=True -> /users
    return _get_user(username)


class TestUsersAccess:
    """Доступ к списку пользователей."""

    @pytest.mark.asyncio
    async def test_users_requires_auth(self, client: AsyncClient):
        response = await client.get("/users", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]

    @pytest.mark.asyncio
    async def test_users_forbidden_for_editor(self, editor_client: AsyncClient):
        response = await editor_client.get("/users")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_users_forbidden_for_reader(self, reader_client: AsyncClient):
        response = await reader_client.get("/users")
        assert response.status_code == 403


class TestUsersList:
    """Список и сортировка пользователей."""

    @pytest.mark.asyncio
    async def test_sorted_by_role_then_username(self, admin_client: AsyncClient):
        """Сначала admin, потом editor, потом reader; внутри роли — по логину."""
        await _create_user(admin_client, "z_reader", "reader")
        await _create_user(admin_client, "b_editor", "editor")
        await _create_user(admin_client, "a_editor", "editor")
        await _create_user(admin_client, "z_admin", "admin")
        await _create_user(admin_client, "a_reader", "reader")

        response = await admin_client.get("/users")
        assert response.status_code == 200
        text = response.text

        # admin раньше editor, editor раньше reader
        assert text.index("z_admin") < text.index("a_editor")
        assert text.index("b_editor") < text.index("a_reader")

        # внутри роли — по логину
        assert text.index("a_editor") < text.index("b_editor")
        assert text.index("a_reader") < text.index("z_reader")


class TestUserRoleUpdate:
    """Смена роли пользователя."""

    @pytest.mark.asyncio
    async def test_update_role(self, admin_client: AsyncClient):
        user = await _create_user(admin_client, "role_target", "reader")
        response = await admin_client.post(
            f"/users/{user['id']}/role",
            data={"role": "editor"},
        )
        assert response.status_code == 200  # follow_redirects=True -> /users
        assert _get_user("role_target")["role"] == "editor"

    @pytest.mark.asyncio
    async def test_invalid_role_rejected(self, admin_client: AsyncClient):
        user = await _create_user(admin_client, "bad_role_target", "reader")
        response = await admin_client.post(
            f"/users/{user['id']}/role",
            data={"role": "owner"},
        )
        assert response.status_code == 400
        assert _get_user("bad_role_target")["role"] == "reader"

    @pytest.mark.asyncio
    async def test_cannot_change_own_role(self, admin_client: AsyncClient):
        admin = _get_user("admin")
        response = await admin_client.post(
            f"/users/{admin['id']}/role",
            data={"role": "reader"},
        )
        assert response.status_code == 400
        assert _get_user("admin")["role"] == "admin"

    @pytest.mark.asyncio
    async def test_update_missing_user(self, admin_client: AsyncClient):
        response = await admin_client.post(
            "/users/999999/role",
            data={"role": "reader"},
        )
        assert response.status_code == 404


class TestUserDelete:
    """Удаление пользователя."""

    @pytest.mark.asyncio
    async def test_delete_user(self, admin_client: AsyncClient):
        user = await _create_user(admin_client, "delete_me", "reader")
        response = await admin_client.post(f"/users/{user['id']}/delete")
        assert response.status_code == 200  # follow_redirects=True -> /users
        assert _get_user("delete_me") is None

    @pytest.mark.asyncio
    async def test_cannot_delete_self(self, admin_client: AsyncClient):
        admin = _get_user("admin")
        response = await admin_client.post(f"/users/{admin['id']}/delete")
        assert response.status_code == 400
        assert _get_user("admin") is not None

    @pytest.mark.asyncio
    async def test_delete_missing_user(self, admin_client: AsyncClient):
        response = await admin_client.post("/users/999999/delete")
        assert response.status_code == 404
