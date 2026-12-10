# Спринт 0: Настройка окружения и минимальный запуск

## Статус: Завершён

## Что сделано
- Создана Docker-конфигурация: `Dockerfile`, `docker-compose.yml`
- Инициализирован `requirements.txt` с зависимостями: FastAPI, uvicorn, Jinja2, python-multipart, markdown, nh3, argon2-cffi, pytest, pytest-asyncio, httpx
- Создана структура проекта согласно `PROJECT.md`:
  - `app/__init__.py` — Python-пакет
  - `app/main.py` — точка входа FastAPI с эндпоинтом `GET /health`
- Настроен Docker Compose: порт 8000, volume для hot-reload (`./app:/app/app`)

## Архитектурные решения
- SQLite вместо PostgreSQL для MVP (упрощение локальной разработки и CI)
- Jinja2 + минимальный нативный JS (`fetch` для предпросмотра) вместо React/Vue/HTMX — без лишних зависимостей
- `uvicorn` как ASGI-сервер (совместимость с FastAPI)

---

# Спринт 1: Модель страниц, CRUD, пути, Markdown + XSS

## Статус: Завершён

## Что сделано
- **База данных:** создана таблица `pages` с полями `id`, `path`, `title`, `content`, `created_at`, `updated_at`
- **CRUD для страниц:**
  - `GET /pages/` — список всех страниц
  - `GET /pages/new` — форма создания
  - `POST /pages/new` — создание страницы
  - `GET /pages/{path}` — просмотр страницы
  - `GET /pages/{path}/edit` — форма редактирования
  - `POST /pages/{path}/edit` — обновление страницы
  - `POST /pages/{path}/delete` — удаление страницы
- **Иерархические пути:** поддержка вложенных URL (`/docs/nlp`, `/docs/nlp/api`)
- **Markdown-рендеринг:** `markdown.markdown()` → `nh3.clean()` → очищенный HTML
- **XSS-защита:** все пользовательские данные проходят очистку через `nh3` перед сохранением
- **HTML-шаблоны:** `base.html`, `index.html`, `page.html`, `edit.html`
- **Тесты:** 17 тестов (CRUD + XSS + иерархические пути), все проходят

## Архитектурные решения
- `nh3.clean()` вместо `nh3.markdown()` — в библиотеке nh3 нет функции `markdown()`, используется `clean()` с whitelist-тегами
- Порядок роутов: более специфичные (`/{path}/edit`) ДО catch-all (`/{path:path}`), иначе catch-all перехватит запрос
- Путь нормализуется в каждом handler'е: ведущий слэш добавляется, trailing слэш убирается
- Путь к БД читается из `os.environ` при каждом запросе — позволяет переопределять в тестах
- `pytest-asyncio` добавлен в `requirements.txt` для поддержки async-тестов

## Тесты (18 passed)
- `TestPageList` (2): пустой список, список со страницами
- `TestPageCreate` (3): форма, создание, дубликат → 409
- `TestPageView` (3): просмотр, 404, иерархический путь `/docs/nlp`
- `TestPageEdit` (3): форма, обновление, переименование
- `TestPageDelete` (2): удаление, удаление несуществующей → 404
- `TestXSS` (5): `<script>alert(1)</script>`, `<img onerror>`, `<iframe>`, безопасный Markdown, fenced code blocks

## Исправления после Спринта 1
- Добавлен `extensions=["fenced_code"]` в `markdown.markdown()` — блоки кода ```python теперь рендерятся корректно в `<pre><code>`

# Спринт 1.1: Хранение сырого Markdown + исправление формы редактирования

## Статус: Завершён

## Что изменено
- **Архитектура хранения:** теперь в БД сохраняется сырой Markdown, а не HTML
  - `create_page`: `content` сохраняется как есть (без `render_markdown`)
  - `update_page`: `content` сохраняется как есть
  - `view_page`: рендеринг `render_markdown(content)` перед передачей в шаблон
- **XSS-защита:** nh3.clean() вызывается при рендеринге в `view_page`, а не при сохранении
- **Исправление 422 ошибки:** в `edit.html` при редактировании `name="new_path"`, при создании `name="path"`
- **Textarea:** теперь показывает Markdown, а не HTML

## Тесты (18 passed) — все прошли
- XSS-тесты подтверждают: `<script>` удаляется nh3 при рендеринге
- Markdown-рендеринг: `**bold**` → `<strong>`, fenced code → `<pre><code>`

## Что дальше
- Спринт 3: Аутентификация и авторизация (argon2, роли: admin, editor, reader)

---

# Спринт 2: Поиск, теги, дерево страниц (навигации)

## Статус: Завершён

## Что сделано
- **База данных:** добавлены таблицы `tags` (id, name) и `page_tags` (page_id, tag_id) — многие-ко-многим
- **Поиск:**
  - `GET /search?q=...` — поиск по title И content
  - Регистронезависимый через `LOWER(title) LIKE LOWER(?)`
  - Экранирование `%` и `_` через `ESCAPE '\\'`
  - Пустой запрос → пустой результат (200, не 500)
- **Теги:**
  - `GET /pages/tags` — список всех тегов с количеством страниц
  - `POST /pages/tags/{tag_name}?page_path=...` — добавление страницы к тегу
  - Теги создаются автоматически при сохранении страницы
  - Неиспользуемые теги автоматически удаляются
- **Дерево навигации:**
  - Функция `build_tree()` — построение дерева из плоского списка
  - Jinja2-фильтр `|build_tree`
  - Макрос `render_tree(nodes, depth=0)` — рекурсивный рендеринг
  - Промежуточные сегменты создаются всегда, узел без страницы = папка
- **Фильтрация по тегу:**
  - `GET /pages?tag=...` — фильтрация страниц по тегу через JOIN
  - DISTINCT предотвращает дублирование страниц с несколькими тегами
  - Отображение текущего тега в заголовке + ссылка сброса
  - Теги в `/pages/tags` — кликабельные ссылки на `/pages?tag=...
- **Интеграция с CRUD:**
  - `POST /pages/new` и `POST /pages/{path}/edit` принимают поле `tags`
  - `_save_page_tags()` — DELETE старых связей → CREATE новых → удаление неиспользуемых тегов
  - `view_page` загружает теги страницы через `get_page_tags()`
- **Шаблоны:**
  - `search.html` — форма поиска + результаты
  - `tags.html` — список тегов
  - `base.html` — ссылки «Поиск», «Теги» + дерево навигации
  - `edit.html` — поле ввода тегов
  - `page.html` — отображение тегов под контентом

## Архитектурные решения
- Теги хранятся ТОЛЬКО в `tags` + `page_tags`, без колонки в `pages`
- Без колонки `public` в `tags` — `public` это обычный тег по имени
- Миграция только через `CREATE TABLE IF NOT EXISTS` (без ALTER TABLE)
- `_save_page_tags()` всегда делает DELETE перед INSERT — гарантирует консистентность
- `build_tree()` создаёт промежуточные узлы даже без страницы — для корректной иерархии

## Тесты (31 passed)
- `TestPageList` (2): пустой список, список со страницами
- `TestPageCreate` (3): форма, создание, дубликат → 409
- `TestPageView` (3): просмотр, 404, иерархический путь `/docs/nlp`
- `TestPageEdit` (3): форма, обновление, переименование
- `TestPageDelete` (2): удаление, удаление несуществующей → 404
- `TestXSS` (5): `<script>alert(1)</script>`, `<img onerror>`, `<iframe>`, безопасный Markdown, fenced code blocks
- `TestSearch` (4): поиск по title, поиск по content, пустой запрос, нет результатов
- `TestTags` (3): создание с тегами, список тегов, обновление тегов (удаление старых)
- `TestTree` (3): иерархия, одна страница, пустое дерево
- `TestTagFilter` (3): фильтрация по тегу, без фильтра все страницы, переход из /pages/tags

---

# Спринт 3: Аутентификация и авторизация

## Статус: Завершён

## Что сделано
- **База данных:** добавлены таблицы `users` (id, username, password_hash, role, created_at) и `sessions` (id, user_id, token, expires_at, created_at)
- **Аутентификация:**
  - `GET/POST /login` — форма входа, проверка учётных данных, создание сессии, установка cookie (httponly, samesite=lax, max_age=86400)
  - `POST /logout` — удаление сессии из БД, очистка cookie
  - `GET/POST /register` — создание новых пользователей (только для admin)
- **Пароли:** хэширование через `argon2-cffi` (PasswordHasher)
- **Admin при старте:** `create_admin_if_not_exists()` — создаёт admin из переменных окружения `ADMIN_USERNAME`/`ADMIN_PASSWORD` (по умолчанию admin/admin)
- **Авторизация:**
  - `get_current_user()` — зависимость FastAPI, извлекает пользователя из cookie session_token, при отсутствии → RedirectResponse('/login', status_code=302)
  - `require_role()` — фабрика зависимости для проверки роли
- **Фильтрация по ролям:**
  - Reader: видит только страницы с тегом `public` (список, поиск, просмотр)
  - Reader при просмотре non-public страницы → 404 (не раскрываем существование)
  - Неавторизованный → 302 на /login (не 401)
  - Editor/Admin: полный доступ к CRUD
  - Только Admin: регистрация новых пользователей
- **Интерфейс:**
  - Отображение текущего пользователя и роли в навбаре
  - Кнопки «Создать», «Редактировать», «Удалить» только для editor/admin
  - Созданы шаблоны `login.html`, `register.html`

## Архитектурные решения
- Cookie-сессии (token в БД) вместо JWT — проще логаут, одним запросом проверяется валидность
- `RedirectResponse('/login', status_code=302)` вместо 401 для браузерных роутов — пользователь перенаправляется на форму входа
- Reader non-public → 404 (не 403) — не раскрываем факт существования страницы
- `VerifyMismatchError` из `argon2.exceptions` — правильное исключение для проверки пароля
- Разделение фикстур: `client` (чистый), `auth_client` (автологин admin), `admin_client`, `editor_client`, `reader_client`
- Старые 33 теста используют `auth_client` — backward compatibility
- CSRF для MVP пропущен — cookie с `samesite="Lax"` даёт базовую защиту

## Тесты (97 passed)
- `test_pages.py` (46): CRUD, XSS, поиск, теги, дерево, предпросмотр Markdown, теги reader, `build_tree`, очистка связей.
- `test_auth.py` (33): логин, логаут, регистрация, роли, admin из окружения, reader UI.
- `test_users.py` (11): доступ, сортировка, смена роли, удаление.
- `test_export.py` (7): структура ZIP, корневой index.md, zip-slip, доступ по ролям.

## Исправления после прогона тестов
- `app/routers/auth.py`: добавлен `import sqlite3` — повторная регистрация username теперь возвращает 409, а не падает с `NameError`.

---

# Сессия: Завершение Спринта 3

## Статус: ✅ ЗАВЕРШЁН

## Итог
- **95 тестов проходят** (30 старых + 33 новых auth + остальные)
- Все требования Спринта 3 выполнены:
  - Аутентификация: регистрация, логин, логаут, cookie-сессии
  - Пароли хэшируются через argon2
  - Admin создаётся автоматически при старте
  - Авторизация: reader/editor/admin с разными правами
  - Reader видит только страницы с тегом `public`
  - Интерфейс: показ пользователя, кнопки только для editor/admin
  - Документация: PROGRESS.md, DECISIONS.md обновлены

## Проверочный эндпоинт
- **GET /test** — добавлен как проверочный (smoke) эндпоинт для демонстрации навыка `add-wiki-endpoint`
  - Ответ: `{"status": "ok", "endpoint": "test"}`
  - Требует авторизации (редирект на /login без сессии)
  - Не входит в MVP
  - Тесты: `tests/test_smoke.py` (2 passed)
  - Скриншоты: `docs/img/adding_test_endpoint.png` (вызов навыка), `docs/img/test_endpoint_result.png` (ответ)

## Что дальше
- Спринт 4: Экспорт всех страниц в `.md` (только для admin)
- Возможность установки тега public при создании/редактировании страницы
- Смена пароля, восстановление пароля (отложено)
- `app/auth.py`: неавторизованный редирект теперь явно 302 (`status.HTTP_302_FOUND`), как зафиксировано в документации; раньше `RedirectResponse` по умолчанию отдавал 307.
- `app/routers/pages.py`: список страниц объявлен как `@router.get("")` вместо `"/"`; `GET /pages` больше не делает лишний 307 на `/pages/` до проверки авторизации.
- `tests/test_pages.py`: все обращения `client` заменены на `auth_client` — миграция фикстур была выполнена только в сигнатурах.
- `tests/test_auth.py`: проверки редиректов переведены на `follow_redirects=False` и ожидание 303 для POST; для авторизованного reader ожидается 403, а не редирект на `/login`; `set-cookie` проверяется в ответе на POST `/login`.
- В `.venv` добавлен `pytest-asyncio==0.23.8` — `pytest` из виртуального окружения теперь собирает тесты.

## Дополнительные исправления (найдены при проверке)
- `app/templates/base.html`: ссылка «Выход» заменена на POST-форму с кнопкой. `GET /logout` по-прежнему возвращает 405, потому что маршрут сознательно объявлен только для POST.
- `app/templates/base.html`: для admin добавлена ссылка «Пользователи» на `/users`; создание пользователя — с этой страницы.
- `app/routers/auth.py` (`register_form`): передаётся `current_user`, поэтому на странице регистрации отображается навбар с пользователем и выходом.
- `app/routers/pages.py` (`edit_page_form`): форма редактирования теперь подгружает текущие теги через `get_page_tags()` и передаёт `current_user`. Раньше поле тегов было пустым, и сохранение формы без ручного ввода тегов удаляло все теги страницы.
- `app/routers/pages.py` (`list_tags`): на `/pages/tags` передаётся `current_user`, поэтому в навбаре снова видны пользователь и ссылка «Создать страницу».
- Добавлены регрессионные тесты: `test_logout_link_uses_post_form`, `test_edit_form_prefills_tags_and_user`, `test_tags_page_shows_current_user`, `test_admin_sees_users_link`.

## Доработки после спринта 3 (долги)
- **Предпросмотр Markdown:** `POST /pages/preview` (только admin/editor) рендерит контент через `render_markdown()` + `nh3` и возвращает HTML; в `edit.html` добавлены кнопка «Предпросмотр» и контейнер. 5 тестов в `TestPreview`.
- **Admin из окружения:** `docker-compose.yml` пробрасывает `ADMIN_USERNAME`/`ADMIN_PASSWORD` (с дефолтами), добавлен `.env.example`, `.env` в `.gitignore`. Тест `test_admin_created_from_env` проверяет создание admin с паролем из env.
- **Управление пользователями:** новый `app/routers/users.py` и `app/templates/users.html`:
  - `GET /users` — список, сортировка admin → editor → reader, внутри роли по логину;
  - `POST /users/{id}/role` — смена роли;
  - `POST /users/{id}/delete` — удаление пользователя и его сессий;
  - нельзя менять собственную роль и удалять себя;
  - регистрация после создания редиректит на `/users`.
  11 тестов в `test_users.py`.
- **README:** добавлены переменные окружения, раздел про пользователей, предпросмотр, экспорт и ссылки на Swagger/OpenAPI и `docs/API.md`.

## Reader: корректная пустая выдача и запрет формы создания
- `GET /pages/new` теперь возвращает 403 для reader — раньше форма открывалась, хотя POST всё равно был запрещён.
- На `/pages` для reader при отсутствии public-страниц выводится «Пока нет публичных страниц», без ссылки «Создайте первую».
- Для reader страница `/pages/tags` показывает только теги страниц с тегом `public`, не раскрывая теги приватных страниц.
- 4 теста: `test_reader_cannot_open_create_form`, `test_reader_empty_list_message`, `test_reader_list_only_public`, `test_reader_tags_hide_non_public`.

## Спринт 4: Экспорт страниц
- **`app/routers/export.py`:** `GET /export` (только admin) собирает ZIP со всеми страницами.
- Сырой Markdown сохраняется в `.md`-файлы: `/docs/nlp` → `docs/nlp.md`, `/docs/nlp/api` → `docs/nlp/api.md`, корневая `/` → `index.md`.
- Имена очищаются от недопустимых символов и `..` (защита от zip-slip), коллизии получают суффикс `_2`.
- В навбаре admin появилась ссылка «Экспорт» на `/export`.
- 7 тестов в `test_export.py`: структура, содержимое, корневой `index.md`, zip-slip, 302 без сессии, 403 для editor/reader, ссылка в навбаре.
- **Документация:** добавлены `docs/API.md` (эндпоинты, роли, коды ответов, curl-примеры) и `docs/HARNESS.md` (схема Rules → Skills → контекст → проверки).

## Дерево страниц: исправлена вложенность
- `build_tree()` складывал дочерние сегменты в тот же словарь, что и `_page`/`_children`, поэтому `_dict_to_list()` видел пустой `_children` и дерево показывало только `docs`.
- Теперь обход идёт по `node["_children"]`, вложенность `docs → course1 → introduction` отображается.
- Корневая страница `/` больше не ломает `_dict_to_list()` — она добавляется отдельным узлом.
- 3 теста: `test_build_tree_nested`, `test_build_tree_intermediate_folder`, `test_build_tree_root_page`.

## Приведение документации к коду
- Убрано упоминание HTMX: фактически используется Jinja2 + `fetch` для предпросмотра; правило `stack.md` и `DECISIONS.md` обновлены.
- Удалён неиспользуемый `SECRET_KEY` из `docker-compose.yml`, `.env.example` и README.
- `docs/ai/PROJECT.MD` переименован в `PROJECT.md`; структура обновлена под фактические файлы (`auth.py`, `routers/users.py`, `routers/export.py`), убраны несуществующие `crud.py` и `static/`.
- `docs/API.md`: `GET /pages/new` помечен как admin/editor.

## Теги: счётчик и осиротевшие связи
- **Симптом:** тег `public` показывал 2 страницы, хотя реально была одна.
- **Причина:** `page_tags` хранил связь с уже удалённой страницей. SQLite не включает FOREIGN KEY по умолчанию, а `delete_page` удалял только строку `pages`.
- **Исправление:**
  - `delete_page` сначала удаляет `page_tags` страницы, затем страницу и неиспользуемые теги;
  - `init_db()` при старте чистит осиротевшие `page_tags` (несуществующая страница/тег) и неиспользуемые теги;
  - счётчик тегов считает `COUNT(DISTINCT p.id)` с `JOIN pages`, а не строки `page_tags`.
- 2 теста: `test_delete_page_cleans_tag_links`, `test_tag_count_ignores_orphan_links`.

## Результат
`pytest`: **97 passed** (46 страничных + 33 auth + 11 users + 7 export) — и в глобальном Python, и в `.venv`.

## Что дальше
- Отчёт по нормоконтролю: черновик — `docs/report/REPORT_DRAFT.md`; заполнить титульный лист, оформить по шаблону кафедры, добавить скриншоты, источники и подпись.
- Скриншот вызова навыка `add-wiki-endpoint` в GigaCode (`session-handoff` уже подтверждён скриншотом `docs/img/session-handoff.png`).
- При необходимости: смена пароля/восстановление, тег `public` в форме редактирования.
