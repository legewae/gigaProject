import sqlite3

import markdown
import nh3
from datetime import datetime, timezone
from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.database import get_connection
from app.auth import get_current_user

router = APIRouter(prefix="/pages", tags=["pages"])


# --- Утилиты ---

def render_markdown(raw_content: str) -> str:
    """
    Преобразует Markdown-текст в HTML и очищает от XSS через nh3.
    Использует nh3.clean() — whitelists-список тегов,
    разрешённых в Markdown-выводе (<p>, <strong>, <em>, <code>, <pre>,
    <ul>, <ol>, <li>, <a>, <blockquote>, <h1>-<h6>).
    """
    html = markdown.markdown(raw_content, extensions=["fenced_code"])
    cleaned = nh3.clean(html)
    return cleaned


def now_iso() -> str:
    """Возвращает текущее время в формате ISO 8601 (UTC)."""
    return datetime.now(timezone.utc).isoformat()


def normalize_path(raw_path: str) -> str:
    """
    Нормализует путь: добавляет ведущий слэш, убирает trailing слэш.
    Пример: 'docs/nlp' → '/docs/nlp', '/docs/nlp/' → '/docs/nlp'
    """
    normalized = "/" + raw_path.strip().lstrip("/")
    if normalized != "/":
        normalized = normalized.rstrip("/")
    return normalized


def _save_page_tags(connection: sqlite3.Connection, page_id: int, tags_str: str) -> None:
    """
    Сохраняет теги для страницы.
    1. Удаляет все старые связи page_tags для этой страницы.
    2. Парсит tags_str по запятой.
    3. Создаёт теги (ON CONFLICT DO NOTHING).
    4. Создаёт связи page_tags.
    5. Удаляет неиспользуемые теги из таблицы tags.
    """
    # Удаляем все старые связи
    connection.execute(
        "DELETE FROM page_tags WHERE page_id = ?",
        (page_id,),
    )

    if not tags_str or not tags_str.strip():
        # Удаляем неиспользуемые теги
        connection.execute(
            """DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM page_tags)"""
        )
        connection.commit()
        return

    tag_names = [t.strip() for t in tags_str.split(",") if t.strip()]
    for tag_name in tag_names:
        # Создаём тег, если не существует
        connection.execute(
            """INSERT INTO tags (name) VALUES (?)
               ON CONFLICT(name) DO NOTHING""",
            (tag_name,),
        )
        # Получаем id тега
        cursor = connection.execute(
            "SELECT id FROM tags WHERE name = ?", (tag_name,)
        )
        tag_row = cursor.fetchone()
        tag_id = tag_row["id"]
        # Создаём связь
        connection.execute(
            """INSERT OR IGNORE INTO page_tags (page_id, tag_id)
               VALUES (?, ?)""",
            (page_id, tag_id),
        )

    # Удаляем неиспользуемые теги
    connection.execute(
        """DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM page_tags)"""
    )
    connection.commit()


def get_page_tags(connection: sqlite3.Connection, page_id: int) -> list[str]:
    """
    Возвращает список имён тегов для страницы по page_id.
    """
    cursor = connection.execute(
        """SELECT t.name FROM tags t
           JOIN page_tags pt ON t.id = pt.tag_id
           WHERE pt.page_id = ?
           ORDER BY t.name ASC""",
        (page_id,),
    )
    return [row["name"] for row in cursor.fetchall()]


def build_tree(pages: list[dict]) -> list[dict]:
    """
    Строит дерево навигации из плоского списка страниц.
    Каждый узел: {path: str, page: dict|None, children: list}
    Промежуточные сегменты создаются всегда, даже если страницы с таким path нет.
    Узел без страницы рендерится как папка (без ссылки).
    """
    tree: dict = {}
    root_page = None

    for page in pages:
        path = page["path"]
        parts = [p for p in path.split("/") if p]  # убираем пустые части
        if not parts:
            # Корневая страница "/" не является сегментом дерева
            root_page = page
            continue

        node = None
        current_children = tree
        for part in parts:
            if part not in current_children:
                current_children[part] = {"_page": None, "_children": {}}
            node = current_children[part]
            current_children = node["_children"]
        # Если это реальная страница, сохраняем данные
        if node is not None:
            node["_page"] = page

    def _dict_to_list(d: dict) -> list[dict]:
        result = []
        for key in sorted(d.keys()):
            node = d[key]
            entry: dict = {
                "path": key,
                "page": node["_page"],
                "children": _dict_to_list(node["_children"]),
            }
            result.append(entry)
        return result

    result = _dict_to_list(tree)
    if root_page is not None:
        result.insert(0, {"path": "/", "page": root_page, "children": []})
    return result


# --- Роуты ---

@router.get("")
async def list_pages(request: Request, tag: str = Query(default="")):
    """
    Отображает список всех страниц.
    Опциональная фильтрация по тегу через query-параметр ?tag=...
    Для reader — только страницы с тегом public.
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    connection = get_connection()
    try:
        if tag and tag.strip():
            # Фильтрация по тегу: JOIN pages + page_tags + tags
            if current_user["role"] == "reader":
                # Reader видит только страницы с тегом public, которые также имеют указанный тег
                cursor = connection.execute(
                    """SELECT DISTINCT p.path, p.title, p.created_at, p.updated_at
                       FROM pages p
                       JOIN page_tags pt ON p.id = pt.page_id
                       JOIN tags t ON pt.tag_id = t.id
                       WHERE t.name = ?
                       AND p.id IN (
                           SELECT p2.id FROM pages p2
                           JOIN page_tags pt2 ON p2.id = pt2.page_id
                           JOIN tags t2 ON pt2.tag_id = t2.id
                           WHERE t2.name = 'public'
                       )
                       ORDER BY p.path ASC""",
                    (tag.strip(),),
                )
            else:
                cursor = connection.execute(
                    """SELECT DISTINCT p.path, p.title, p.created_at, p.updated_at
                       FROM pages p
                       JOIN page_tags pt ON p.id = pt.page_id
                       JOIN tags t ON pt.tag_id = t.id
                       WHERE t.name = ?
                       ORDER BY p.path ASC""",
                    (tag.strip(),),
                )
        else:
            if current_user["role"] == "reader":
                # Reader видит только страницы с тегом public
                cursor = connection.execute(
                    """SELECT DISTINCT p.path, p.title, p.created_at, p.updated_at
                       FROM pages p
                       JOIN page_tags pt ON p.id = pt.page_id
                       JOIN tags t ON pt.tag_id = t.id
                       WHERE t.name = 'public'
                       ORDER BY p.path ASC"""
                )
            else:
                # Все страницы
                cursor = connection.execute(
                    "SELECT path, title, created_at, updated_at FROM pages ORDER BY path ASC"
                )
        pages = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        "index.html",
        {"request": request, "pages": pages, "current_tag": tag.strip() if tag.strip() else None, "current_user": current_user}
    )


@router.post("/preview")
async def preview_page(request: Request, content: str = Form(default="")):
    """Предпросмотр Markdown без сохранения страницы. Только admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для предпросмотра",
        )

    return HTMLResponse(render_markdown(content))


@router.get("/new")
async def new_page_form(request: Request):
    """Форма создания новой страницы. Только для admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для создания страницы",
        )

    return request.app.state.templates.TemplateResponse(
        "edit.html",
        {
            "request": request,
            "page": None,
            "title": "Создание страницы",
            "current_user": current_user,
        }
    )


@router.post("/new")
async def create_page(
    request: Request,
    path: str = Form(...),
    title: str = Form(...),
    content: str = Form(...),
    tags: str = Form(default=""),
):
    """Создаёт новую страницу. Контент сохраняется как сырой Markdown. Только для admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для создания страницы",
        )

    # Нормализуем путь: добавляем ведущий слэш, убираем trailing слэш
    path = normalize_path(path)

    # Сохраняем сырой Markdown — рендеринг происходит при отображении
    connection = get_connection()
    try:
        connection.execute(
            """INSERT INTO pages (path, title, content, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (path, title, content, now_iso(), now_iso()),
        )
        connection.commit()

        # Получаем id созданной страницы
        page_id = connection.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Сохраняем теги
        _save_page_tags(connection, page_id, tags)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Страница с путём {path} уже существует",
        )
    finally:
        connection.close()

    return RedirectResponse(
        url=f"/pages{path}",
        status_code=status.HTTP_303_SEE_OTHER
    )


# ВАЖНО: более специфичные роуты ДО catch-all /{path:path}
# Иначе /{path:path} перехватит /edit-test/edit как path="edit-test/edit"

@router.get("/{path:path}/edit")
async def edit_page_form(request: Request, path: str):
    """Форма редактирования существующей страницы. Только для admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для редактирования страницы",
        )

    path = normalize_path(path)
    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id, path, title, content FROM pages WHERE path = ?",
            (path,),
        )
        page = cursor.fetchone()
        if page is not None:
            page = dict(page)
            # Подставляем текущие теги, чтобы сохранение формы их не потеряло
            page["tags"] = ", ".join(get_page_tags(connection, page["id"]))
    finally:
        connection.close()

    if page is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Страница не найдена"
        )

    return request.app.state.templates.TemplateResponse(
        "edit.html",
        {
            "request": request,
            "page": page,
            "title": "Редактирование страницы",
            "current_user": current_user,
        },
    )


@router.post("/{path:path}/edit")
async def update_page(
    request: Request,
    path: str,
    new_path: str = Form(...),
    title: str = Form(...),
    content: str = Form(...),
    tags: str = Form(default=""),
):
    """Обновляет существующую страницу. Контент сохраняется как сырой Markdown. Только для admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для редактирования страницы",
        )

    path = normalize_path(path)
    # Нормализуем новый путь
    new_path = normalize_path(new_path)

    # Сохраняем сырой Markdown — рендеринг происходит при отображении
    connection = get_connection()
    try:
        # Проверяем, не занял ли новый путь другая страница
        cursor = connection.execute(
            "SELECT id FROM pages WHERE path = ? AND path != ?",
            (new_path, path),
        )
        if cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Страница с путём {new_path} уже существует",
            )

        connection.execute(
            """UPDATE pages SET path = ?, title = ?, content = ?, updated_at = ? WHERE path = ?""",
            (new_path, title, content, now_iso(), path),
        )
        connection.commit()

        # Получаем id страницы (по новому пути)
        cursor = connection.execute(
            "SELECT id FROM pages WHERE path = ?", (new_path,)
        )
        page_id = cursor.fetchone()["id"]

        # Обновляем теги
        _save_page_tags(connection, page_id, tags)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Страница с путём {new_path} уже существует",
        )
    finally:
        connection.close()

    # Перенаправляем на новый путь (если изменился)
    redirect_path = new_path if new_path != path else path
    return RedirectResponse(
        url=f"/pages{redirect_path}",
        status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/{path:path}/delete")
async def delete_page(request: Request, path: str):
    """Удаляет страницу. Только для admin/editor."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для удаления страницы",
        )

    path = normalize_path(path)
    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id FROM pages WHERE path = ?",
            (path,),
        )
        page = cursor.fetchone()
        if page is None:
            deleted = False
        else:
            page_id = page["id"]
            # Сначала связи: FK в SQLite не включены по умолчанию
            connection.execute(
                "DELETE FROM page_tags WHERE page_id = ?", (page_id,)
            )
            connection.execute("DELETE FROM pages WHERE id = ?", (page_id,))
            connection.execute(
                "DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM page_tags)"
            )
            connection.commit()
            deleted = True
    finally:
        connection.close()

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Страница не найдена"
        )

    return RedirectResponse(
        url="/pages",
        status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/tags")
async def list_tags(request: Request):
    """Отображает список всех тегов с количеством страниц."""
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    connection = get_connection()
    try:
        if current_user["role"] == "reader":
            # Reader видит только теги страниц с тегом public
            cursor = connection.execute(
                """SELECT t.id, t.name,
                          COUNT(DISTINCT pt.page_id) AS page_count
                   FROM tags t
                   JOIN page_tags pt ON t.id = pt.tag_id
                   JOIN pages p ON p.id = pt.page_id
                   WHERE p.id IN (
                       SELECT p2.id FROM pages p2
                       JOIN page_tags pt2 ON p2.id = pt2.page_id
                       JOIN tags t2 ON pt2.tag_id = t2.id
                       WHERE t2.name = 'public'
                   )
                   GROUP BY t.id, t.name
                   ORDER BY t.name ASC"""
            )
        else:
            cursor = connection.execute(
                """SELECT t.id, t.name,
                          COUNT(DISTINCT p.id) AS page_count
                   FROM tags t
                   LEFT JOIN page_tags pt ON t.id = pt.tag_id
                   LEFT JOIN pages p ON p.id = pt.page_id
                   GROUP BY t.id
                   ORDER BY t.name ASC"""
            )
        tags = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        "tags.html",
        {"request": request, "tags": tags, "current_user": current_user}
    )


@router.post("/tags/{tag_name}")
async def add_tag_to_page(
    request: Request,
    tag_name: str,
    page_path: str = Form(default="")
):
    """
    Добавляет страницу к тегу. Тег создаётся, если не существует.
    page_path передаётся как скрытое поле в форме.
    Только для admin/editor.
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав для изменения тегов",
        )

    tag = tag_name.strip()
    if not tag:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Имя тега не может быть пустым"
        )

    page_path = normalize_path(page_path)

    connection = get_connection()
    try:
        # Создаём тег, если не существует
        connection.execute(
            """INSERT INTO tags (name) VALUES (?)
               ON CONFLICT(name) DO NOTHING""",
            (tag,),
        )
        # Получаем id тега
        cursor = connection.execute(
            "SELECT id FROM tags WHERE name = ?", (tag,)
        )
        tag_row = cursor.fetchone()
        tag_id = tag_row["id"]

        # Проверяем что страница существует
        cursor = connection.execute(
            "SELECT id FROM pages WHERE path = ?", (page_path,)
        )
        page_row = cursor.fetchone()
        if page_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Страница не найдена"
            )
        page_id = page_row["id"]

        # Связываем страницу с тегом (игнорируем дубликаты)
        connection.execute(
            """INSERT OR IGNORE INTO page_tags (page_id, tag_id)
               VALUES (?, ?)""",
            (page_id, tag_id),
        )
        connection.commit()
    finally:
        connection.close()

    return RedirectResponse(
        url=f"/pages{page_path}",
        status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/{path:path}")
async def view_page(request: Request, path: str):
    """Отображает страницу по полному пути (включая иерархические).
    Рендерит Markdown в HTML с очисткой через nh3 перед передачей в шаблон.
    Для reader — только страницы с тегом public (иначе 404).
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    path = normalize_path(path)
    connection = get_connection()
    try:
        cursor = connection.execute(
            "SELECT id, path, title, content, created_at, updated_at FROM pages WHERE path = ?",
            (path,),
        )
        page = cursor.fetchone()

        if page is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Страница не найдена"
            )

        page_dict = dict(page)

        # Для reader — проверка тега public
        if current_user["role"] == "reader":
            page_tags = get_page_tags(connection, page_dict["id"])
            if "public" not in page_tags:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Страница не найдена"
                )

        # Рендерим Markdown в HTML с XSS-очисткой
        page_dict["content"] = render_markdown(page_dict["content"])

        # Загружаем теги страницы
        page_id = page_dict["id"]
        page_dict["tags"] = get_page_tags(connection, page_id)
    finally:
        connection.close()

    return request.app.state.templates.TemplateResponse(
        "page.html",
        {"request": request, "page": page_dict, "current_user": current_user},
    )
