"""
Экспорт всех страниц в ZIP с .md-файлами, повторяющими структуру путей.
Доступен только роли admin.
"""

import io
import re
import zipfile

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response

from app.auth import get_current_user
from app.database import get_connection


router = APIRouter(tags=["export"])

# Символы, недопустимые в именах файлов Windows
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"\\|?*\x00-\x1f]')


def _safe_parts(page_path: str) -> list[str]:
    """Разбивает путь страницы на безопасные сегменты (без .. и мусора)."""
    parts = []
    for raw_part in page_path.split("/"):
        if not raw_part or raw_part in (".", ".."):
            continue
        parts.append(_INVALID_FILENAME_CHARS.sub("_", raw_part))
    return parts


def _entry_name(page_path: str, used: set[str]) -> str:
    """Возвращает уникальное имя .md-файла в архиве."""
    parts = _safe_parts(page_path)
    base = "/".join(parts) if parts else "index"
    candidate = f"{base}.md"
    counter = 2
    while candidate in used:
        candidate = f"{base}_{counter}.md"
        counter += 1
    used.add(candidate)
    return candidate


@router.get("/export")
async def export_pages(request: Request):
    """
    Скачивает ZIP со всеми страницами.
    Путь /docs/nlp превращается в docs/nlp.md; корневая страница — в index.md.
    """
    current_user = await get_current_user(request)
    if isinstance(current_user, RedirectResponse):
        return current_user

    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Экспорт доступен только admin",
        )

    connection = get_connection()
    try:
        rows = connection.execute(
            "SELECT path, content FROM pages ORDER BY path ASC"
        ).fetchall()
    finally:
        connection.close()

    buffer = io.BytesIO()
    used_names: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for row in rows:
            archive.writestr(
                _entry_name(row["path"], used_names),
                row["content"] or "",
            )

    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="miniwiki-export.zip"',
        },
    )
