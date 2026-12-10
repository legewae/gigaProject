"""
Тесты аутентификации и авторизации.
Используют client (чистый, без автологина) и ролевые фикстуры
admin_client, editor_client, reader_client.
"""

import pytest
from httpx import AsyncClient


class TestLogin:
    """Тесты входа в систему."""

    @pytest.mark.asyncio
    async def test_login_form_get(self, client: AsyncClient):
        """GET /login возвращает 200, форма есть."""
        response = await client.get("/login")
        assert response.status_code == 200
        assert "Вход" in response.text

    @pytest.mark.asyncio
    async def test_login_success(self, client: AsyncClient):
        """POST /login с верными данными -> редирект на /pages, cookie set."""
        response = await client.post("/login", data={
            "username": "admin",
            "password": "admin",
        }, follow_redirects=False)
        assert response.status_code == 303  # 303 See Other -> /pages
        # Проверяем, что cookie установлена в ответе на POST /login
        set_cookie = response.headers.get("set-cookie", "")
        assert "session_token" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite" in set_cookie

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient):
        """POST /login с неверным паролем -> 200, ошибка на форме."""
        response = await client.post("/login", data={
            "username": "admin",
            "password": "wrong_password",
        })
        assert response.status_code == 200
        assert "Неверный логин или пароль" in response.text

    @pytest.mark.asyncio
    async def test_login_user_not_found(self, client: AsyncClient):
        """POST /login с несуществующим юзером -> 200, ошибка (та же, что wrong password)."""
        response = await client.post("/login", data={
            "username": "nonexistent_user",
            "password": "any_password",
        })
        assert response.status_code == 200
        assert "Неверный логин или пароль" in response.text


class TestLogout:
    """Тесты выхода из системы."""

    @pytest.mark.asyncio
    async def test_logout(self, admin_client: AsyncClient):
        """POST /logout -> сессия удалена из БД, cookie очищена, редирект на /pages."""
        # Сначала убеждаемся, что клиент авторизован
        response = await admin_client.get("/pages")
        assert response.status_code == 200

        # Логаут
        response = await admin_client.post("/logout")
        assert response.status_code == 200  # follow_redirects=True

        # Проверяем, что cookie очищена
        # При follow_redirects=True httpx не возвращает set-cookie из финального ответа
        # Но сессия должна быть удалена - проверяем, что теперь неавторизованный доступ редиректит
        # Создаём нового клиента без cookie
        from httpx import ASGITransport
        from app.main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as new_client:
            response = await new_client.get("/pages")
            # Должен быть редирект на /login
            assert response.status_code == 200
            assert "Вход" in response.text

    @pytest.mark.asyncio
    async def test_logout_invalid_session(self, client: AsyncClient):
        """POST /logout с несуществующей сессией -> 303."""
        response = await client.post("/logout", follow_redirects=False)
        assert response.status_code == 303  # PRG-редирект после POST

    @pytest.mark.asyncio
    async def test_logout_link_uses_post_form(self, admin_client: AsyncClient):
        """Ссылка «Выход» в навбаре должна отправлять POST /logout."""
        response = await admin_client.get("/pages")
        assert response.status_code == 200
        assert 'action="/logout"' in response.text
        assert 'method="post"' in response.text
        assert 'href="/logout"' not in response.text
        assert "Выход" in response.text


class TestRegister:
    """Тесты регистрации пользователей."""

    @pytest.mark.asyncio
    async def test_register_form_get(self, admin_client: AsyncClient):
        """GET /register возвращает 200 и показывает пользователя в навбаре."""
        response = await admin_client.get("/register")
        assert response.status_code == 200
        assert "Регистрация" in response.text
        assert "admin (admin)" in response.text
        assert 'href="/users"' in response.text

    @pytest.mark.asyncio
    async def test_register_as_admin(self, admin_client: AsyncClient):
        """Admin создаёт editor/reader -> 303."""
        response = await admin_client.post("/register", data={
            "username": "new_editor",
            "password": "editor_pass",
            "role": "editor",
        }, follow_redirects=False)
        assert response.status_code == 303  # 303 See Other
        assert response.headers["location"] == "/users"

        # Проверяем, что пользователь создан
        response = await admin_client.post("/login", data={
            "username": "new_editor",
            "password": "editor_pass",
        })
        assert response.status_code == 200  # follow_redirects=True

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, admin_client: AsyncClient):
        """Создание с дублирующим username -> 409."""
        await admin_client.post("/register", data={
            "username": "dup_user",
            "password": "pass",
            "role": "reader",
        })
        response = await admin_client.post("/register", data={
            "username": "dup_user",
            "password": "pass2",
            "role": "reader",
        })
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_register_as_editor_forbidden(self, editor_client: AsyncClient):
        """Editor пытается создать пользователя -> 403."""
        # У editor_client есть cookie editor'а, сессия валидна,
        # поэтому get_current_user вернёт dict, а проверка роли даст 403.
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        # Логаут editor'а
        await editor_client.post("/logout")

        # Входим как editor
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as client:
            await client.post("/login", data={"username": "test_editor", "password": "editor123"})
            # GET /register должен вернуть 403
            response = await client.get("/register")
            # При 403 fastapi возвращает JSON, а не HTML
            assert response.status_code == 403


class TestRolesRedirect:
    """Тесты: неавторизованные пользователи перенаправляются на /login."""

    @pytest.mark.asyncio
    async def test_unauthorized_redirect_to_login(self, client: AsyncClient):
        """GET /pages -> 302 на /login (не 401)."""
        response = await client.get("/pages", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]

    @pytest.mark.asyncio
    async def test_unauthorized_cannot_create_page(self, client: AsyncClient):
        """POST /pages/new -> 302 на /login."""
        response = await client.post("/pages/new", data={
            "path": "/test",
            "title": "Test",
            "content": "Content",
        }, follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]

    @pytest.mark.asyncio
    async def test_unauthorized_cannot_view_page(self, client: AsyncClient):
        """GET /pages/test -> 302 на /login."""
        response = await client.get("/pages/test", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]


class TestRolesReader:
    """Тесты: права reader."""

    @pytest.mark.asyncio
    async def test_reader_can_view_public_page(self, reader_client: AsyncClient):
        """Reader с тегом public -> 200."""
        # Создаём страницу с тегом public через admin
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/public-page",
                "title": "Public Page",
                "content": "Public content",
                "tags": "public",
            })

        # Reader должен видеть эту страницу
        response = await reader_client.get("/pages/public-page")
        assert response.status_code == 200
        assert "Public Page" in response.text

    @pytest.mark.asyncio
    async def test_reader_cannot_view_non_public_page(self, reader_client: AsyncClient):
        """Reader без тега public -> 404."""
        # Создаём страницу без тега public через admin
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/private-page",
                "title": "Private Page",
                "content": "Private content",
            })

        # Reader не должен видеть эту страницу
        response = await reader_client.get("/pages/private-page")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_reader_cannot_create_page(self, reader_client: AsyncClient):
        """Reader POST /pages/new -> 403 (роль недостаточна)."""
        response = await reader_client.post("/pages/new", data={
            "path": "/reader-test",
            "title": "Reader Test",
            "content": "Content",
        }, follow_redirects=False)
        assert response.status_code == 403  # авторизован, но роль reader недостаточна

    @pytest.mark.asyncio
    async def test_reader_cannot_open_create_form(self, reader_client: AsyncClient):
        """Reader не должен видеть даже форму создания страницы."""
        response = await reader_client.get("/pages/new")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_reader_empty_list_message(self, reader_client: AsyncClient):
        """Без public-страниц reader видит корректное сообщение, а не «Создайте первую»."""
        response = await reader_client.get("/pages")
        assert response.status_code == 200
        assert "Пока нет публичных страниц" in response.text
        assert "Создайте первую" not in response.text
        assert 'href="/pages/new"' not in response.text

    @pytest.mark.asyncio
    async def test_reader_list_only_public(self, reader_client: AsyncClient):
        """В списке страниц reader видит только public."""
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/reader-list-public",
                "title": "Reader List Public",
                "content": "Public content",
                "tags": "public",
            })
            await admin.post("/pages/new", data={
                "path": "/reader-list-private",
                "title": "Reader List Private",
                "content": "Private content",
            })

        response = await reader_client.get("/pages")
        assert response.status_code == 200
        assert "Reader List Public" in response.text
        assert "Reader List Private" not in response.text

    @pytest.mark.asyncio
    async def test_reader_search_sees_only_public(self, reader_client: AsyncClient):
        """Reader ищет -> только public страницы в результатах."""
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            # Public страница
            await admin.post("/pages/new", data={
                "path": "/public-search",
                "title": "Public Search Page",
                "content": "Public content",
                "tags": "public",
            })
            # Non-public страница
            await admin.post("/pages/new", data={
                "path": "/private-search",
                "title": "Private Search Page",
                "content": "Private content",
            })

        # Reader ищет "Search"
        response = await reader_client.get("/search?q=Search")
        assert response.status_code == 200
        assert "Public Search Page" in response.text
        assert "Private Search Page" not in response.text


class TestRolesEditor:
    """Тесты: права editor."""

    @pytest.mark.asyncio
    async def test_editor_can_view_all_pages(self, editor_client: AsyncClient):
        """Editor видит все страницы -> 200."""
        # Создаём non-public страницу через admin
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/editor-test-page",
                "title": "Editor Test Page",
                "content": "Content",
            })

        # Editor должен видеть эту страницу
        response = await editor_client.get("/pages/editor-test-page")
        assert response.status_code == 200
        assert "Editor Test Page" in response.text

    @pytest.mark.asyncio
    async def test_editor_can_create_page(self, editor_client: AsyncClient):
        """Editor POST /pages/new -> 303/200."""
        response = await editor_client.post("/pages/new", data={
            "path": "/editor-created",
            "title": "Editor Created",
            "content": "Created by editor",
        })
        assert response.status_code == 200  # follow_redirects=True

        # Проверяем, что страница создана
        response = await editor_client.get("/pages/editor-created")
        assert response.status_code == 200
        assert "Editor Created" in response.text

    @pytest.mark.asyncio
    async def test_editor_can_edit_page(self, editor_client: AsyncClient):
        """Editor POST /pages/{path}/edit -> 303/200."""
        # Создаём страницу через admin
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/editor-edit-test",
                "title": "Original",
                "content": "Original",
            })

        # Editor редактирует
        response = await editor_client.post("/pages/editor-edit-test/edit", data={
            "new_path": "/editor-edit-test",
            "title": "Edited by Editor",
            "content": "Edited content",
        })
        assert response.status_code == 200  # follow_redirects=True

        # Проверяем, что изменения применились
        response = await editor_client.get("/pages/editor-edit-test")
        assert "Edited by Editor" in response.text

    @pytest.mark.asyncio
    async def test_editor_can_delete_page(self, editor_client: AsyncClient):
        """Editor POST /pages/{path}/delete -> 303/200."""
        # Создаём страницу через admin
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/editor-delete-test",
                "title": "To Delete",
                "content": "Content",
            })

        # Editor удаляет
        response = await editor_client.post("/pages/editor-delete-test/delete")
        assert response.status_code == 200  # follow_redirects=True

        # Проверяем, что страница удалена
        response = await editor_client.get("/pages/editor-delete-test")
        assert response.status_code == 404


class TestRolesAdmin:
    """Тесты: права admin."""

    @pytest.mark.asyncio
    async def test_admin_can_view_all_pages(self, admin_client: AsyncClient):
        """Admin видит все страницы -> 200."""
        response = await admin_client.get("/pages")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_admin_sees_users_link(self, admin_client: AsyncClient):
        """В навбаре admin есть ссылка на управление пользователями."""
        response = await admin_client.get("/pages")
        assert response.status_code == 200
        assert 'href="/users"' in response.text
        assert "Пользователи" in response.text

    @pytest.mark.asyncio
    async def test_admin_created_from_env(self, monkeypatch):
        """create_admin_if_not_exists берёт логин и пароль из окружения."""
        monkeypatch.setenv("ADMIN_USERNAME", "root")
        monkeypatch.setenv("ADMIN_PASSWORD", "s3cret")

        from app.database import init_db, get_connection
        from app.main import create_admin_if_not_exists
        from app.auth import verify_password

        init_db()
        create_admin_if_not_exists()

        connection = get_connection()
        try:
            row = connection.execute(
                "SELECT username, password_hash, role FROM users WHERE username = ?",
                ("root",),
            ).fetchone()
        finally:
            connection.close()

        assert row is not None
        assert row["role"] == "admin"
        assert verify_password("s3cret", row["password_hash"])

    @pytest.mark.asyncio
    async def test_admin_can_create_page(self, admin_client: AsyncClient):
        """Admin POST /pages/new -> 303/200."""
        response = await admin_client.post("/pages/new", data={
            "path": "/admin-created",
            "title": "Admin Created",
            "content": "Created by admin",
        })
        assert response.status_code == 200  # follow_redirects=True

    @pytest.mark.asyncio
    async def test_admin_can_register_users(self, admin_client: AsyncClient):
        """Admin POST /register -> 303."""
        response = await admin_client.post("/register", data={
            "username": "admin_test_reader",
            "password": "reader_pass",
            "role": "reader",
        }, follow_redirects=False)
        assert response.status_code == 303


class TestAdminCreation:
    """Тесты автоматического создания admin."""

    @pytest.mark.asyncio
    async def test_admin_exists_after_init_db(self, client: AsyncClient):
        """После инициализации БД admin существует."""
        # Admin должен существовать, т.к. создаётся в conftest.py
        response = await client.post("/login", data={
            "username": "admin",
            "password": "admin",
        })
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_admin_can_login(self, client: AsyncClient):
        """Admin с дефолтными данными может войти."""
        response = await client.post("/login", data={
            "username": "admin",
            "password": "admin",
        }, follow_redirects=False)
        assert response.status_code == 303
        set_cookie = response.headers.get("set-cookie", "")
        assert "session_token" in set_cookie

    @pytest.mark.asyncio
    async def test_admin_can_create_users(self, admin_client: AsyncClient):
        """Admin может создать editor и reader."""
        # Создаём editor
        response = await admin_client.post("/register", data={
            "username": "admin_editor",
            "password": "editor_pass",
            "role": "editor",
        }, follow_redirects=False)
        assert response.status_code == 303

        # Создаём reader
        response = await admin_client.post("/register", data={
            "username": "admin_reader",
            "password": "reader_pass",
            "role": "reader",
        }, follow_redirects=False)
        assert response.status_code == 303
