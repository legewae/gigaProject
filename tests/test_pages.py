import re

import pytest
from httpx import AsyncClient

from app.database import get_connection
from app.routers.pages import build_tree


class TestPageList:
    """Тесты списка страниц."""

    @pytest.mark.asyncio
    async def test_list_pages_empty(self, auth_client: AsyncClient):
        """Список страниц пуст при отсутствии страниц."""
        response = await auth_client.get("/pages")
        assert response.status_code == 200
        assert "Страниц пока нет".encode("utf-8") in response.content

    @pytest.mark.asyncio
    async def test_list_pages_with_data(self, auth_client: AsyncClient):
        """Список страниц содержит созданные страницы."""
        # Создаём страницу
        await auth_client.post("/pages/new", data={
            "path": "/test-page",
            "title": "Test Page",
            "content": "Hello world",
        })
        # Проверяем список
        response = await auth_client.get("/pages")
        assert response.status_code == 200
        assert b"Test Page" in response.content
        assert b"/test-page" in response.content


class TestPageCreate:
    """Тесты создания страниц."""

    @pytest.mark.asyncio
    async def test_new_page_form(self, auth_client: AsyncClient):
        """Форма создания страницы доступна."""
        response = await auth_client.get("/pages/new")
        assert response.status_code == 200
        assert "Создание страницы".encode("utf-8") in response.content

    @pytest.mark.asyncio
    async def test_create_page(self, auth_client: AsyncClient):
        """Создание страницы через POST."""
        response = await auth_client.post("/pages/new", data={
            "path": "/docs/intro",
            "title": "Introduction",
            "content": "# Hello\n\nWelcome to MiniWiki.",
        })
        # follow_redirects=True → финальный статус 200 после редиректа
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_create_duplicate_page(self, auth_client: AsyncClient):
        """Попытка создать страницу с дублирующим путём возвращает 409."""
        await auth_client.post("/pages/new", data={
            "path": "/duplicate",
            "title": "First",
            "content": "Content 1",
        })
        response = await auth_client.post("/pages/new", data={
            "path": "/duplicate",
            "title": "Second",
            "content": "Content 2",
        })
        assert response.status_code == 409


class TestPageView:
    """Тесты просмотра страниц."""

    @pytest.mark.asyncio
    async def test_view_page(self, auth_client: AsyncClient):
        """Просмотр существующей страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/view-test",
            "title": "View Test",
            "content": "Content to view",
        })
        response = await auth_client.get("/pages/view-test")
        assert response.status_code == 200
        assert b"View Test" in response.content
        assert b"Content to view" in response.content

    @pytest.mark.asyncio
    async def test_view_page_not_found(self, auth_client: AsyncClient):
        """Просмотр несуществующей страницы возвращает 404."""
        response = await auth_client.get("/pages/nonexistent")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_hierarchical_path(self, auth_client: AsyncClient):
        """Иерархический путь /docs/nlp работает корректно."""
        await auth_client.post("/pages/new", data={
            "path": "/docs/nlp",
            "title": "NLP Docs",
            "content": "Natural Language Processing",
        })
        response = await auth_client.get("/pages/docs/nlp")
        assert response.status_code == 200
        assert b"NLP Docs" in response.content


class TestPageEdit:
    """Тесты редактирования страниц."""

    @pytest.mark.asyncio
    async def test_edit_page_form(self, auth_client: AsyncClient):
        """Форма редактирования доступна."""
        await auth_client.post("/pages/new", data={
            "path": "/edit-test",
            "title": "Original",
            "content": "Original content",
        })
        response = await auth_client.get("/pages/edit-test/edit")
        assert response.status_code == 200
        assert "Редактирование страницы".encode("utf-8") in response.content

    @pytest.mark.asyncio
    async def test_update_page(self, auth_client: AsyncClient):
        """Обновление страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/update-test",
            "title": "Original Title",
            "content": "Original content",
        })
        response = await auth_client.post("/pages/update-test/edit", data={
            "new_path": "/update-test",
            "title": "Updated Title",
            "content": "Updated content",
        })
        # follow_redirects=True → финальный статус 200
        assert response.status_code == 200

        # Проверяем, что изменения применились
        response = await auth_client.get("/pages/update-test")
        assert b"Updated Title" in response.content
        assert b"Updated content" in response.content

    @pytest.mark.asyncio
    async def test_rename_page(self, auth_client: AsyncClient):
        """Изменение пути страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/old-path",
            "title": "Rename Test",
            "content": "Content",
        })
        response = await auth_client.post("/pages/old-path/edit", data={
            "new_path": "/new-path",
            "title": "Rename Test",
            "content": "Content",
        })
        # follow_redirects=True → финальный статус 200
        assert response.status_code == 200

        # Проверяем, что старая страница удалена
        response = await auth_client.get("/pages/old-path")
        assert response.status_code == 404

        # Проверяем, что новая страница существует
        response = await auth_client.get("/pages/new-path")
        assert response.status_code == 200
        assert b"Rename Test" in response.content

    @pytest.mark.asyncio
    async def test_edit_form_prefills_tags_and_user(self, auth_client: AsyncClient):
        """Форма редактирования показывает текущие теги и пользователя."""
        await auth_client.post("/pages/new", data={
            "path": "/tag-edit-test",
            "title": "Tag Edit",
            "content": "Content",
            "tags": "alpha, beta",
        })
        response = await auth_client.get("/pages/tag-edit-test/edit")
        assert response.status_code == 200
        match = re.search(r'name="tags" value="([^"]*)"', response.text)
        assert match is not None
        assert match.group(1) == "alpha, beta"
        assert "admin (admin)" in response.text

        # Сохраняем форму с тем значением тегов, которое было в поле:
        # теги не должны потеряться
        await auth_client.post("/pages/tag-edit-test/edit", data={
            "new_path": "/tag-edit-test",
            "title": "Tag Edit",
            "content": "Content",
            "tags": match.group(1),
        })
        response = await auth_client.get("/pages/tag-edit-test")
        assert response.status_code == 200
        assert b"alpha" in response.content
        assert b"beta" in response.content


class TestPageDelete:
    """Тесты удаления страниц."""

    @pytest.mark.asyncio
    async def test_delete_page(self, auth_client: AsyncClient):
        """Удаление страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/delete-test",
            "title": "To Delete",
            "content": "Content",
        })
        response = await auth_client.post("/pages/delete-test/delete")
        # follow_redirects=True → финальный статус 200 после редиректа на /pages
        assert response.status_code == 200

        # Проверяем, что страница удалена
        response = await auth_client.get("/pages/delete-test")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_not_found(self, auth_client: AsyncClient):
        """Удаление несуществующей страницы возвращает 404."""
        response = await auth_client.post("/pages/nonexistent/delete")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_page_cleans_tag_links(self, auth_client: AsyncClient):
        """Удаление страницы не оставляет осиротевших page_tags."""
        await auth_client.post("/pages/new", data={
            "path": "/delete-tags-test",
            "title": "Delete Tags",
            "content": "Content",
            "tags": "public, temp-tag",
        })

        connection = get_connection()
        try:
            page = connection.execute(
                "SELECT id FROM pages WHERE path = ?", ("/delete-tags-test",)
            ).fetchone()
            page_id = page["id"]
        finally:
            connection.close()

        response = await auth_client.post("/pages/delete-tags-test/delete")
        assert response.status_code == 200

        connection = get_connection()
        try:
            links = connection.execute(
                "SELECT COUNT(*) FROM page_tags WHERE page_id = ?", (page_id,)
            ).fetchone()[0]
        finally:
            connection.close()
        assert links == 0

        response = await auth_client.get("/pages/tags")
        assert response.status_code == 200
        assert "public" not in response.text
        assert "temp-tag" not in response.text


class TestXSS:
    """Критические тесты XSS-безопасности."""

    @pytest.mark.asyncio
    async def test_xss_script_in_content(self, auth_client: AsyncClient):
        """
        Тест XSS: ввод <script>alert(1)</script> в контенте.
        Скрипт НЕ должен выполняться — тег <script> должен быть удалён nh3.
        """
        xss_payload = '<script>alert(1)</script>'
        await auth_client.post("/pages/new", data={
            "path": "/xss-test",
            "title": "XSS Test",
            "content": xss_payload,
        })
        response = await auth_client.get("/pages/xss-test")
        assert response.status_code == 200
        # Критично: тег <script> НЕ должен присутствовать в HTML-ответе
        assert "<script>" not in response.text.lower()
        assert "<script" not in response.text.lower()

    @pytest.mark.asyncio
    async def test_xss_html_in_title(self, auth_client: AsyncClient):
        """
        Тест XSS: ввод <img src=x onerror=alert(1)> в заголовке.
        Jinja2 автоматически экранирует вывод, поэтому тег должен быть
        представлен как текстовая строка, а не выполнен.
        """
        xss_payload = '<img src=x onerror=alert(1)>'
        await auth_client.post("/pages/new", data={
            "path": "/xss-title-test",
            "title": xss_payload,
            "content": "Safe content",
        })
        response = await auth_client.get("/pages/xss-title-test")
        assert response.status_code == 200
        # Jinja2 автоматически экранирует title через {{ page.title }}
        # Тег <img> должен быть экранирован как текст
        assert "<img" not in response.text.lower() or "&lt;img" in response.text

    @pytest.mark.asyncio
    async def test_xss_iframe_in_content(self, auth_client: AsyncClient):
        """
        Тест XSS: ввод <iframe> в контенте.
        Iframe должен быть удалён nh3.
        """
        xss_payload = '<iframe src="https://evil.com"></iframe>'
        await auth_client.post("/pages/new", data={
            "path": "/xss-iframe-test",
            "title": "Iframe XSS Test",
            "content": xss_payload,
        })
        response = await auth_client.get("/pages/xss-iframe-test")
        assert response.status_code == 200
        assert "<iframe" not in response.text.lower()

    @pytest.mark.asyncio
    async def test_safe_html_preserved(self, auth_client: AsyncClient):
        """
        Безопасный Markdown должен корректно рендериться.
        Теги <strong>, <h1>, <p> и т.д. должны присутствовать.
        """
        await auth_client.post("/pages/new", data={
            "path": "/safe-markdown",
            "title": "Safe Markdown",
            "content": "# Заголовок\n\n**Жирный текст** и *курсив*",
        })
        response = await auth_client.get("/pages/safe-markdown")
        assert response.status_code == 200
        # Безопасные теги должны присутствовать
        assert "<h1>" in response.text
        assert "<strong>" in response.text or "<b>" in response.text
        assert "<em>" in response.text or "<i>" in response.text

    @pytest.mark.asyncio
    async def test_fenced_code_blocks(self, auth_client: AsyncClient):
        """
        Блоки кода в формате fenced code (```python) должны рендериться
        в <pre><code>...</code></pre>.
        """
        content = """# Код

```python
def hello():
    print("Hello, World!")
```
"""
        await auth_client.post("/pages/new", data={
            "path": "/code-test",
            "title": "Code Block Test",
            "content": content,
        })
        response = await auth_client.get("/pages/code-test")
        assert response.status_code == 200
        # Fenced code blocks должны рендериться в <pre><code>
        assert "<pre" in response.text
        assert "<code" in response.text


class TestPreview:
    """Предпросмотр Markdown без сохранения страницы."""

    @pytest.mark.asyncio
    async def test_preview_renders_markdown(self, auth_client: AsyncClient):
        """Admin/editor получает отрендеренный и очищенный HTML."""
        response = await auth_client.post("/pages/preview", data={
            "content": "# Заголовок\n\n**Жирный** и *курсив*",
        })
        assert response.status_code == 200
        assert "<h1>" in response.text
        assert "<strong>" in response.text
        assert "<em>" in response.text or "<i>" in response.text

    @pytest.mark.asyncio
    async def test_preview_sanitizes_html(self, auth_client: AsyncClient):
        """Предпросмотр не должен возвращать <script>."""
        response = await auth_client.post("/pages/preview", data={
            "content": "<script>alert(1)</script>",
        })
        assert response.status_code == 200
        assert "<script" not in response.text.lower()

    @pytest.mark.asyncio
    async def test_preview_requires_auth(self, client: AsyncClient):
        """Без сессии предпросмотр редиректит на /login."""
        response = await client.post(
            "/pages/preview",
            data={"content": "# x"},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert "/login" in response.headers["location"]

    @pytest.mark.asyncio
    async def test_preview_forbidden_for_reader(self, reader_client: AsyncClient):
        """Reader не может пользоваться предпросмотром."""
        response = await reader_client.post("/pages/preview", data={
            "content": "# x",
        })
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_edit_form_has_preview_button(self, auth_client: AsyncClient):
        """В форме редактирования есть кнопка и контейнер предпросмотра."""
        await auth_client.post("/pages/new", data={
            "path": "/preview-test",
            "title": "Preview",
            "content": "# Hello",
        })
        response = await auth_client.get("/pages/preview-test/edit")
        assert response.status_code == 200
        assert "Предпросмотр" in response.text
        assert "/pages/preview" in response.text


class TestSearch:
    """Тесты поиска по страницам."""

    @pytest.mark.asyncio
    async def test_search_by_title(self, auth_client: AsyncClient):
        """Поиск по заголовку находит страницу."""
        await auth_client.post("/pages/new", data={
            "path": "/search-title-test",
            "title": "Search Title Test",
            "content": "Some content",
        })
        response = await auth_client.get("/search?q=Search+Title")
        assert response.status_code == 200
        assert b"Search Title Test" in response.content

    @pytest.mark.asyncio
    async def test_search_by_content(self, auth_client: AsyncClient):
        """Поиск по содержимому находит страницу."""
        await auth_client.post("/pages/new", data={
            "path": "/search-content-test",
            "title": "Content Test Page",
            "content": "This page has searchable content inside",
        })
        response = await auth_client.get("/search?q=searchable+content")
        assert response.status_code == 200
        assert b"Content Test Page" in response.content

    @pytest.mark.asyncio
    async def test_search_empty_query(self, auth_client: AsyncClient):
        """Пустой поисковый запрос возвращает 200 и пустой результат, не 500."""
        response = await auth_client.get("/search?q=")
        assert response.status_code == 200
        # Проверяем что нет ошибок и страница загружена
        assert "Поиск".encode("utf-8") in response.content

    @pytest.mark.asyncio
    async def test_search_no_results(self, auth_client: AsyncClient):
        """Поиск по несуществующему термину возвращает 200 и сообщение о пустом результате."""
        response = await auth_client.get("/search?q=zzzznonexistentzzzz")
        assert response.status_code == 200
        # Проверяем что нет ошибок и страница загружена
        assert "Поиск".encode("utf-8") in response.content


class TestTags:
    """Тесты работы с тегами."""

    @pytest.mark.asyncio
    async def test_create_page_with_tags(self, auth_client: AsyncClient):
        """Создание страницы с тегами сохраняет теги в БД."""
        response = await auth_client.post("/pages/new", data={
            "path": "/tagged-page",
            "title": "Tagged Page",
            "content": "Page with tags",
            "tags": "python, wiki, test",
        })
        assert response.status_code == 200

        # Проверяем, что страница существует и теги отображаются
        response = await auth_client.get("/pages/tagged-page")
        assert response.status_code == 200
        assert b"python" in response.content
        assert b"wiki" in response.content
        assert b"test" in response.content

    @pytest.mark.asyncio
    async def test_list_tags(self, auth_client: AsyncClient):
        """Список тегов отображается корректно."""
        await auth_client.post("/pages/new", data={
            "path": "/tag-list-test",
            "title": "Tag List Test",
            "content": "Content",
            "tags": "alpha, beta",
        })
        response = await auth_client.get("/pages/tags")
        assert response.status_code == 200
        assert b"alpha" in response.content
        assert b"beta" in response.content

    @pytest.mark.asyncio
    async def test_tag_count_ignores_orphan_links(self, auth_client: AsyncClient):
        """Счётчик тега не учитывает page_tags без существующей страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/tag-count-test",
            "title": "Tag Count",
            "content": "Content",
            "tags": "public",
        })

        connection = get_connection()
        try:
            tag = connection.execute(
                "SELECT id FROM tags WHERE name = ?", ("public",)
            ).fetchone()
            # Осиротевшая связь: страницы 999999 нет
            connection.execute(
                "INSERT INTO page_tags (page_id, tag_id) VALUES (?, ?)",
                (999999, tag["id"]),
            )
            connection.commit()
        finally:
            connection.close()

        response = await auth_client.get("/pages/tags")
        assert response.status_code == 200
        match = re.search(
            r'<a href="/pages\?tag=public">public</a></td>\s*<td>(\d+)</td>',
            response.text,
        )
        assert match is not None
        assert match.group(1) == "1"

    @pytest.mark.asyncio
    async def test_tags_page_shows_current_user(self, auth_client: AsyncClient):
        """Страница тегов показывает текущего пользователя в навбаре."""
        response = await auth_client.get("/pages/tags")
        assert response.status_code == 200
        assert "admin (admin)" in response.text
        assert "/pages/new" in response.text

    @pytest.mark.asyncio
    async def test_reader_tags_hide_non_public(self, reader_client: AsyncClient):
        """Reader не должен видеть теги страниц без тега public."""
        from httpx import ASGITransport, AsyncClient
        from app.main import app

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as admin:
            await admin.post("/login", data={"username": "admin", "password": "admin"})
            await admin.post("/pages/new", data={
                "path": "/reader-tags-public",
                "title": "Public Tagged",
                "content": "Content",
                "tags": "public, open-tag",
            })
            await admin.post("/pages/new", data={
                "path": "/reader-tags-private",
                "title": "Private Tagged",
                "content": "Content",
                "tags": "secret-tag",
            })

        response = await reader_client.get("/pages/tags")
        assert response.status_code == 200
        assert "open-tag" in response.text
        assert "secret-tag" not in response.text

    @pytest.mark.asyncio
    async def test_update_page_tags(self, auth_client: AsyncClient):
        """Изменение тегов страницы обновляет связи в БД, старые удаляются."""
        # Создаём страницу с тегами
        await auth_client.post("/pages/new", data={
            "path": "/tag-update-test",
            "title": "Tag Update",
            "content": "Original",
            "tags": "old-tag",
        })
        # Обновляем страницу с новыми тегами
        response = await auth_client.post("/pages/tag-update-test/edit", data={
            "new_path": "/tag-update-test",
            "title": "Tag Update",
            "content": "Updated",
            "tags": "new-tag",
        })
        assert response.status_code == 200

        # Проверяем, что новые теги отображаются
        response = await auth_client.get("/pages/tag-update-test")
        assert response.status_code == 200
        assert b"new-tag" in response.content
        assert b"old-tag" not in response.content

        # Проверяем что удалённый тег исчез из GET /pages/tags
        response = await auth_client.get("/pages/tags")
        assert response.status_code == 200
        assert b"old-tag" not in response.content
        assert b"new-tag" in response.content


class TestTree:
    """Тесты дерева навигации."""

    def test_build_tree_nested(self):
        """build_tree вкладывает дочерние сегменты в children, а не в корень."""
        pages = [
            {"path": "/docs"},
            {"path": "/docs/nlp"},
            {"path": "/docs/nlp/api"},
            {"path": "/other"},
        ]
        tree = build_tree(pages)

        assert [node["path"] for node in tree] == ["docs", "other"]
        docs = tree[0]
        assert docs["page"]["path"] == "/docs"
        assert [child["path"] for child in docs["children"]] == ["nlp"]

        nlp = docs["children"][0]
        assert nlp["page"]["path"] == "/docs/nlp"
        assert [child["path"] for child in nlp["children"]] == ["api"]
        assert nlp["children"][0]["page"]["path"] == "/docs/nlp/api"

    def test_build_tree_intermediate_folder(self):
        """Промежуточный узел без страницы остаётся папкой."""
        tree = build_tree([{"path": "/docs/nlp/api"}])

        docs = tree[0]
        assert docs["page"] is None
        assert docs["children"][0]["path"] == "nlp"
        assert docs["children"][0]["page"] is None
        assert docs["children"][0]["children"][0]["page"]["path"] == "/docs/nlp/api"

    def test_build_tree_root_page(self):
        """Корневая страница не ломает построение дерева."""
        root = {"path": "/"}
        tree = build_tree([root])

        assert tree == [{"path": "/", "page": root, "children": []}]

    @pytest.mark.asyncio
    async def test_tree_shows_hierarchy(self, auth_client: AsyncClient):
        """Дерево навигации отображает иерархию страниц."""
        await auth_client.post("/pages/new", data={
            "path": "/docs",
            "title": "Docs Root",
            "content": "Root",
        })
        await auth_client.post("/pages/new", data={
            "path": "/docs/nlp",
            "title": "NLP Docs",
            "content": "NLP",
        })
        await auth_client.post("/pages/new", data={
            "path": "/docs/nlp/api",
            "title": "NLP API",
            "content": "API",
        })
        response = await auth_client.get("/pages")
        assert response.status_code == 200
        # Дерево должно содержать все пути
        assert b"/docs" in response.content
        assert b"/docs/nlp" in response.content
        assert b"/docs/nlp/api" in response.content

    @pytest.mark.asyncio
    async def test_tree_single_page(self, auth_client: AsyncClient):
        """Одна страница отображается без вложенности."""
        await auth_client.post("/pages/new", data={
            "path": "/single",
            "title": "Single Page",
            "content": "Content",
        })
        response = await auth_client.get("/pages")
        assert response.status_code == 200
        assert b"/single" in response.content

    @pytest.mark.asyncio
    async def test_tree_empty(self, auth_client: AsyncClient):
        """Нет страниц — дерево пустое, без ошибок."""
        response = await auth_client.get("/pages")
        assert response.status_code == 200
        # Должно быть сообщение о том что страниц нет
        assert "Страниц пока нет".encode("utf-8") in response.content


class TestTagFilter:
    """Тесты фильтрации страниц по тегу."""

    @pytest.mark.asyncio
    async def test_filter_by_tag(self, auth_client: AsyncClient):
        """Фильтрация по тегу показывает только страницы с этим тегом."""
        await auth_client.post("/pages/new", data={
            "path": "/python-page",
            "title": "Python Page",
            "content": "Python content",
            "tags": "python",
        })
        await auth_client.post("/pages/new", data={
            "path": "/js-page",
            "title": "JS Page",
            "content": "JS content",
            "tags": "javascript",
        })
        await auth_client.post("/pages/new", data={
            "path": "/no-tags",
            "title": "No Tags",
            "content": "No tags content",
        })

        # Фильтруем по тегу python
        response = await auth_client.get("/pages?tag=python")
        assert response.status_code == 200
        assert b"Python Page" in response.content
        assert b"JS Page" not in response.content
        assert b"No Tags" not in response.content

    @pytest.mark.asyncio
    async def test_filter_empty_shows_all(self, auth_client: AsyncClient):
        """Без параметра tag показываются все страницы."""
        await auth_client.post("/pages/new", data={
            "path": "/page-a",
            "title": "Page A",
            "content": "A",
            "tags": "tag1",
        })
        await auth_client.post("/pages/new", data={
            "path": "/page-b",
            "title": "Page B",
            "content": "B",
            "tags": "tag2",
        })

        response = await auth_client.get("/pages")
        assert response.status_code == 200
        assert b"Page A" in response.content
        assert b"Page B" in response.content

    @pytest.mark.asyncio
    async def test_filter_by_tag_from_tags_page(self, auth_client: AsyncClient):
        """Переход по тегу из /pages/tags работает корректно."""
        await auth_client.post("/pages/new", data={
            "path": "/wiki-page",
            "title": "Wiki Page",
            "content": "Wiki content",
            "tags": "wiki",
        })

        # Переходим по тегу из списка тегов
        response = await auth_client.get("/pages?tag=wiki")
        assert response.status_code == 200
        assert b"Wiki Page" in response.content


class TestSearchCyrillic:
    """Тесты поиска по кириллице (COLLATE NOCASE)."""

    @pytest.mark.asyncio
    async def test_search_cyrillic_lowercase(self, auth_client: AsyncClient):
        """Поиск по кириллице с маленькой буквы находит страницу."""
        await auth_client.post("/pages/new", data={
            "path": "/проверка",
            "title": "Проверка",
            "content": "Тестовая страница для проверки поиска",
        })
        # Ищем с маленькой буквы
        response = await auth_client.get("/search?q=проверка")
        assert response.status_code == 200
        assert "Проверка" in response.text

    @pytest.mark.asyncio
    async def test_search_cyrillic_content(self, auth_client: AsyncClient):
        """Поиск по кириллице в содержимом работает."""
        await auth_client.post("/pages/new", data={
            "path": "/документация",
            "title": "Документация",
            "content": "Здесь находится подробная документация по проекту",
        })
        response = await auth_client.get("/search?q=документация")
        assert response.status_code == 200
        assert "Документация" in response.text
