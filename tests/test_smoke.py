"""
Проверочные (smoke) тесты эндпоинтов.
"""

import pytest
from httpx import AsyncClient


class TestSmoke:
    """Тесты проверочных эндпоинтов."""

    @pytest.mark.asyncio
    async def test_test_endpoint_returns_200(self, auth_client: AsyncClient):
        """GET /test возвращает 200 и правильный JSON."""
        response = await auth_client.get("/test")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "endpoint": "test"}

    @pytest.mark.asyncio
    async def test_test_endpoint_requires_auth(self, client: AsyncClient):
        """GET /test без сессии → 302 на /login."""
        response = await client.get("/test", follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["location"]
