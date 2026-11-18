from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, Query
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database import init_db, get_connection
from app.routers.pages import router as pages_router, build_tree


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Инициализация базы данных при запуске приложения.
    """
    init_db()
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


@app.get("/")
async def root():
    """Перенаправление на список страниц."""
    return RedirectResponse(url="/pages")


@app.get("/health")
async def health():
    return {"status": "ok"}


# Подключаем роутер страниц
def escape_like_term(term: str) -> str:
    """
    Экранирует специальные символы % и _ для LIKE-запроса.
    Возвращает строку, готовую для использования с ESCAPE '\\'.
    """
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@app.get("/search")
async def search_pages(
    request: Request,
    q: str = Query(default="")
):
    """
    Поиск страниц по заголовку и содержимому.
    Пустой запрос возвращает пустой результат (200, не 500).
    Поиск регистронезависимый через LOWER().
    """
    if not q or not q.strip():
        return request.app.state.templates.TemplateResponse(
            "search.html",
            {"request": request, "pages": [], "query": q}
        )

    raw_q = q.strip()
    safe_q = escape_like_term(raw_q)
    search_term = f"%{safe_q}%"

    connection = get_connection()
    try:
        cursor = connection.execute(
            """SELECT path, title, content, created_at, updated_at
               FROM pages
               WHERE LOWER(title) LIKE LOWER(?) ESCAPE '\\'
                  OR LOWER(content) LIKE LOWER(?) ESCAPE '\\'
               ORDER BY title ASC""",
            (search_term, search_term),
        )
        pages = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        "search.html",
        {"request": request, "pages": pages, "query": q}
    )


app.include_router(pages_router)
