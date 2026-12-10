import os
import tempfile
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.database import init_db
from app.auth import hash_password


@pytest.fixture(autouse=True)
def override_db_path():
    """
    Переопределяет путь к БД на временный файл для каждого теста.
    Это изолирует тесты друг от друга и не загрязняет dev-БД.
    """
    original_db_path = os.environ.get("MINIWIKI_DB_PATH")
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        os.environ["MINIWIKI_DB_PATH"] = tmp.name
    yield
    # Очистка: удаляем временный файл
    db_path = os.environ.get("MINIWIKI_DB_PATH")
    if db_path and os.path.exists(db_path):
        os.unlink(db_path)
    if original_db_path:
        os.environ["MINIWIKI_DB_PATH"] = original_db_path
    elif "MINIWIKI_DB_PATH" in os.environ:
        del os.environ["MINIWIKI_DB_PATH"]


@pytest_asyncio.fixture
async def client():
    """Чистый клиент без авторизации — для тестов unauthorized и login."""
    init_db()
    _create_admin()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", follow_redirects=True) as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient):
    """Клиент с автологином admin — для старых 30 тестов в test_pages.py."""
    await client.post("/login", data={"username": "admin", "password": "admin"})
    yield client


@pytest_asyncio.fixture
async def admin_client(client: AsyncClient):
    """Клиент авторизованный как admin."""
    await client.post("/login", data={"username": "admin", "password": "admin"})
    yield client


@pytest_asyncio.fixture
async def editor_client(client: AsyncClient):
    """Клиент авторизованный как editor."""
    # Создаём editor через API admin'а
    await client.post("/login", data={"username": "admin", "password": "admin"})
    await client.post("/register", data={
        "username": "test_editor",
        "password": "editor123",
        "role": "editor",
    })
    await client.post("/logout")
    await client.post("/login", data={"username": "test_editor", "password": "editor123"})
    yield client


@pytest_asyncio.fixture
async def reader_client(client: AsyncClient):
    """Клиент авторизованный как reader."""
    # Создаём reader через API admin'а
    await client.post("/login", data={"username": "admin", "password": "admin"})
    await client.post("/register", data={
        "username": "test_reader",
        "password": "reader123",
        "role": "reader",
    })
    await client.post("/logout")
    await client.post("/login", data={"username": "test_reader", "password": "reader123"})
    yield client


def _create_admin():
    """Создаёт admin в БД (вызывается в фикстуре client)."""
    from app.database import get_connection
    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id FROM users WHERE username = ?", ("admin",)
        )
        if cursor.fetchone() is None:
            connection.execute(
                """INSERT INTO users (username, password_hash, role, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    "admin",
                    hash_password("admin"),
                    "admin",
                    _now_iso(),
                ),
            )
            connection.commit()
    finally:
        connection.close()


def _now_iso() -> str:
    """Возвращает текущее время в формате ISO 8601 (UTC)."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
