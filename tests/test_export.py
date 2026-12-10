"""Тесты экспорта страниц в .md-архив."""

import io
import zipfile

import pytest
from httpx import AsyncClient


async def _create_page(client: AsyncClient, path: str, title: str, content: str):
    response = await client.post("/pages/new", data={
        "path": path,
        "title": title,
        "content": content,
    }, follow_redirects=False)
    assert response.status_code == 303


def _unzip(response) -> zipfile.ZipFile:
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")
    return zipfile.ZipFile(io.BytesIO(response.content))


class TestExport:
    """Экспорт доступен только admin и сохраняет структуру путей."""

    @pytest.mark.asyncio
    async def test_export_preserves_paths(self, admin_client: AsyncClient):
        await _create_page(admin_client, "/docs/nlp", "NLP", "NLP content")
        await _create_page(admin_client, "/docs/nlp/api", "API", "API content")
        await _create_page(admin_client, "/standalone", "Standalone", "Solo")

        archive = _unzip(await admin_client.get("/export"))
        names = set(archive.namelist())

        assert "docs/nlp.md" in names
        assert "docs/nlp/api.md" in names
        assert "standalone.md" in names
        assert archive.read("docs/nlp.md").decode("utf-8") == "NLP content"
        assert archive.read("docs/nlp/api.md").decode("utf-8") == "API content"

    @pytest.mark.asyncio
    async def test_root_page_becomes_index(self, admin_client: AsyncClient):
        await _create_page(admin_client, "/", "Root", "Root content")

        archive = _unzip(await admin_client.get("/export"))
        assert "index.md" in archive.namelist()
        assert archive.read("index.md").decode("utf-8") == "Root content"

    @pytest.mark.asyncio
    async def test_export_does_not_allow_zip_slip(self, admin_client: AsyncClient):
        await _create_page(admin_client, "/../evil", "Evil", "payload")

        archive = _unzip(await admin_client.get("/export"))
        names = archive.namelist()
        assert "../evil.md" not in names
        assert "evil.md" in names

    @pytest.mark.asyncio
    async def test_export_requires_auth(self, client: AsyncClient):
        response = await client.get("/export", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]

    @pytest.mark.asyncio
    async def test_export_forbidden_for_editor(self, editor_client: AsyncClient):
        response = await editor_client.get("/export")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_export_forbidden_for_reader(self, reader_client: AsyncClient):
        response = await reader_client.get("/export")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_admin_sees_export_link(self, admin_client: AsyncClient):
        response = await admin_client.get("/pages")
        assert response.status_code == 200
        assert 'href="/export"' in response.text
