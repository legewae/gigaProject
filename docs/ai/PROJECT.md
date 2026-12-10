# MiniWiki

## 1. Описание продукта
Упрощённый аналог Wiki.js (вики-платформа).
Функционал MVP:
- Страницы с иерархическими путями (например, `/docs/nlp`).
- Markdown-редактор с предпросмотром.
- Аутентификация (роли: admin, editor, reader).
- Поиск, теги, дерево навигации.
- Экспорт всех страниц в `.md` (только для admin).
- Задокументированный REST API.

## 2. Технологический стек
- **Backend:** Python 3.11+, FastAPI.
- **База данных:** SQLite (через встроенный модуль `sqlite3`). Локально файл `data/miniwiki.db`, в Docker — именованный volume `/app/data`. Запрещено использовать SQLAlchemy.
- **Frontend:** Jinja2 + минимальный нативный JS (`fetch` для предпросмотра Markdown). HTMX, Vue и React не используем, чтобы не добавлять зависимости.
- **Markdown:** `markdown` + `nh3` (обязательная очистка HTML от XSS).
- **Аутентификация:** `argon2` для хэширования паролей, cookie-сессии в таблице `sessions`.
- **Тесты:** `pytest` + `httpx`.
- **Запуск:** Docker Compose (`docker compose up --build`).

## 3. Структура каталогов
- `app/` — исходный код FastAPI.
    - `app/main.py` — точка входа, lifespan, `/health`, `/search`.
    - `app/database.py` — подключение к SQLite и инициализация таблиц.
    - `app/auth.py` — хэширование паролей, сессии, `get_current_user`.
    - `app/routers/auth.py` — `/login`, `/logout`, `/register`.
    - `app/routers/pages.py` — CRUD страниц, поиск, теги, дерево, предпросмотр.
    - `app/routers/users.py` — админское управление пользователями.
    - `app/routers/export.py` — экспорт страниц в ZIP с `.md`.
    - `app/templates/` — HTML-шаблоны Jinja2.
- `tests/` — тесты (pytest).
- `docs/ai/` — контекстная память агента.
- `docs/API.md` — описание REST API.
- `docs/HARNESS.md` — схема харнесса.
- `docs/img/` — скриншоты для отчёта.
- `.gigacode/` — правила и навыки (харнесс).

## 4. Принципы разработки
- Сначала Plan, потом Agent.
- Никаких новых библиотек без записи в `DECISIONS.md`.
- Весь пользовательский HTML очищается через `nh3`.
- SQL только параметризованный.