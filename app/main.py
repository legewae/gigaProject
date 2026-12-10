from contextlib import asynccontextmanager
from datetime import datetime
import os

from fastapi import FastAPI, Request, Query
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database import init_db, get_connection
from app.routers.pages import router as pages_router, build_tree
from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.export import router as export_router


def create_admin_if_not_exists():
    """
    Создаёт пользователя admin, если его нет в БД.
    Данные из переменных окружения:
      - ADMIN_USERNAME (по умолчанию: "admin")
      - ADMIN_PASSWORD (по умолчанию: "admin")
    Пароль хэшируется через argon2.
    """
    from app.auth import hash_password

    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD", "admin")

    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        )
        if cursor.fetchone() is None:
            connection.execute(
                """INSERT INTO users (username, password_hash, role, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    username,
                    hash_password(password),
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Инициализация базы данных при запуске приложения.
    Создаёт admin, если его нет.
    """
    init_db()
    create_admin_if_not_exists()
    yield


app = FastAPI(lifespan=lifespan)

# Настройка шаблонизатора Jinja2
app.state.templates = Jinja2Templates(directory="app/templates")


def format_datetime(value: str, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """
    Преобразует строку даты в формат ДД.ММ.ГГГГ ЧЧ:ММ.
    Используется в шаблонах: {{ value|format_datetime }}
    """
    try:
        dt = datetime.fromisoformat(value)
        return dt.strftime(fmt)
    except (ValueError, TypeError):
        return value


# Добавляем кастомные фильтры для Jinja2
app.state.templates.env.filters["format_datetime"] = format_datetime
app.state.templates.env.filters["build_tree"] = build_tree


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/test")
async def test_endpoint(request: Request):
    """
    Проверочный (smoke) эндпоинт для демонстрации навыка.
    Не входит в MVP, нужен только для проверки работы API.
    Требуется авторизация (как у /pages).
    """
    from app.auth import get_current_user
    from fastapi.responses import RedirectResponse

    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    return {"status": "ok", "endpoint": "test"}


@app.get("/")
async def root():
    """Перенаправление на список страниц."""
    return RedirectResponse(url="/pages")


# Подключаем роутер аутентификации (ДО pages_router!)
app.include_router(auth_router)

# Управление пользователями — только admin
app.include_router(users_router)

# Экспорт страниц — только admin
app.include_router(export_router)


@app.get("/search")
async def search_pages(
        request: Request,
        q: str = Query(default="")
):
    """
    Поиск страниц по заголовку и содержимому.
    Регистронезависимый для кириллицы через re.IGNORECASE (в Python).
    Для reader — только страницы с тегом public.
    """
    from app.auth import get_current_user
    from fastapi.responses import RedirectResponse

    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if not q or not q.strip():
        return request.app.state.templates.TemplateResponse(
            "search.html",
            {"request": request, "pages": [], "query": q, "current_user": current_user}
        )

    # Компилируем регулярку с игнорированием регистра
    import re
    pattern = re.compile(re.escape(q.strip()), re.IGNORECASE)

    connection = get_connection()
    try:
        if current_user["role"] == "reader":
            # Reader ищет только среди страниц с тегом public
            cursor = connection.execute(
                """SELECT path, title, content, created_at, updated_at
                   FROM pages
                   WHERE id IN (
                       SELECT p2.id FROM pages p2
                       JOIN page_tags pt2 ON p2.id = pt2.page_id
                       JOIN tags t2 ON pt2.tag_id = t2.id
                       WHERE t2.name = 'public'
                   )
                   ORDER BY title ASC"""
            )
        else:
            # Все страницы
            cursor = connection.execute(
                "SELECT path, title, content, created_at, updated_at FROM pages ORDER BY title ASC"
            )
        all_pages = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    # Фильтруем в Python
    pages = [
        p for p in all_pages
        if pattern.search(p["title"] or "") or pattern.search(p["content"] or "")
    ]

    return request.app.state.templates.TemplateResponse(
        "search.html",
        {"request": request, "pages": pages, "query": q, "current_user": current_user}
    )


# Подключаем роутер страниц
app.include_router(pages_router)
