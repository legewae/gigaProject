# REST API MiniWiki

Базовый URL: `http://localhost:8000`

Авторизация — cookie `session_token`, которая выдаётся после `POST /login` и автоматически отправляется браузером. Для CLI используйте cookie-jar (`curl -c/-b`).

Интерактивная документация FastAPI:

- Swagger UI: `/docs`
- OpenAPI JSON: `/openapi.json`

## Коды ответов

| Код | Когда |
|---|---|
| `200` | Успешный GET или форма с ошибкой валидации |
| `302` | Нет сессии: редирект на `/login` |
| `303` | Успешная POST-мутация: редирект (PRG) |
| `403` | Сессия есть, но роли недостаточно |
| `404` | Страница/пользователь не найдены; reader не видит non-public страницу |
| `409` | Дубликат пути страницы или логина |
| `422` | Не переданы обязательные поля формы |

## Публичные

| Метод | Путь | Описание |
|---|---|---|
| GET | `/health` | Проверка живости, `{"status": "ok"}` |
| GET | `/` | Редирект на `/pages` |
| GET | `/login` | Форма входа |
| POST | `/login` | Вход; поля `username`, `password`; ставит `session_token` |
| POST | `/logout` | Удаляет сессию и cookie |

## Страницы

| Метод | Путь | Роли | Описание |
|---|---|---|---|
| GET | `/pages` | все авторизованные | Список страниц; `?tag=...`; reader — только `public` |
| GET | `/pages/new` | все авторизованные | Форма создания |
| POST | `/pages/new` | admin, editor | Создать страницу: `path`, `title`, `content`, `tags` |
| GET | `/pages/{path}/edit` | admin, editor | Форма редактирования |
| POST | `/pages/{path}/edit` | admin, editor | Обновить: `new_path`, `title`, `content`, `tags` |
| POST | `/pages/{path}/delete` | admin, editor | Удалить страницу |
| GET | `/pages/{path}` | все авторизованные | Просмотр; reader — только `public`, иначе 404 |
| GET | `/pages/tags` | все авторизованные | Список тегов с количеством страниц |
| POST | `/pages/tags/{tag_name}` | admin, editor | Добавить тег к странице (`page_path`) |
| POST | `/pages/preview` | admin, editor | Предпросмотр Markdown (`content`), возвращает очищенный HTML |
| GET | `/search?q=...` | все авторизованные | Поиск по title/content; reader — только `public` |

`path` нормализуется: ведущий `/` добавляется, завершающий `/` убирается. Иерархия: `/docs/nlp/api`.

## Пользователи (только admin)

| Метод | Путь | Описание |
|---|---|---|
| GET | `/users` | Список: admin → editor → reader, внутри роли по логину |
| POST | `/users/{id}/role` | Сменить роль: `role` = `admin` / `editor` / `reader` |
| POST | `/users/{id}/delete` | Удалить пользователя и его сессии |
| GET | `/register` | Форма создания пользователя |
| POST | `/register` | Создать: `username`, `password`, `role` |

Себя изменить/удалить нельзя — вернётся `400`.

## Экспорт (только admin)

| Метод | Путь | Описание |
|---|---|---|
| GET | `/export` | ZIP со всеми страницами; `/docs/nlp` → `docs/nlp.md`, корень → `index.md` |

## Примеры

```bash
# вход и cookie
curl -i -c cookies.txt -X POST http://localhost:8000/login \
  -d "username=admin" -d "password=admin123"

# список страниц
curl -b cookies.txt http://localhost:8000/pages

# создать страницу
curl -b cookies.txt -X POST http://localhost:8000/pages/new \
  -d "path=/docs/nlp" -d "title=NLP" -d "content=# NLP" -d "tags=public"

# предпросмотр
curl -b cookies.txt -X POST http://localhost:8000/pages/preview \
  -d "content=# Hello **world**"

# экспорт
curl -b cookies.txt -o miniwiki-export.zip http://localhost:8000/export
```
