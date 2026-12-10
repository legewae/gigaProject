import os
import sqlite3
from datetime import datetime, timezone

# Путь к директории данных
DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data"
)


def get_db_path() -> str:
    """
    Возвращает путь к файлу БД.
    Проверяет переменную окружения MINIWIKI_DB_PATH (для тестов),
    иначе использует стандартный путь.
    """
    return os.environ.get(
        "MINIWIKI_DB_PATH",
        os.path.join(DB_DIR, "miniwiki.db")
    )

# SQL для создания таблицы pages
CREATE_PAGES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# SQL для создания таблицы tags
CREATE_TAGS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);
"""

# SQL для создания таблицы page_tags (многие-ко-многим)
CREATE_PAGE_TAGS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS page_tags (
    page_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    PRIMARY KEY (page_id, tag_id),
    FOREIGN KEY (page_id) REFERENCES pages(id),
    FOREIGN KEY (tag_id) REFERENCES tags(id)
);
"""

# SQL для создания таблицы users
CREATE_USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'editor', 'reader')),
    created_at TEXT NOT NULL
);
"""

# SQL для создания таблицы sessions
CREATE_SESSIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token TEXT UNIQUE NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);
"""


def get_connection() -> sqlite3.Connection:
    """
    Создаёт и возвращает подключение к SQLite.
    Создаёт директорию data/ и файл БД, если они не существуют.
    """
    db_path = get_db_path()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    """
    Инициализирует базу данных: создаёт таблицы pages, tags, page_tags, users, sessions, если они не существуют.
    Вызывается один раз при запуске приложения.
    """
    connection = get_connection()
    try:
        connection.execute(CREATE_PAGES_TABLE_SQL)
        connection.execute(CREATE_TAGS_TABLE_SQL)
        connection.execute(CREATE_PAGE_TAGS_TABLE_SQL)
        connection.execute(CREATE_USERS_TABLE_SQL)
        connection.execute(CREATE_SESSIONS_TABLE_SQL)

        # SQLite не включает FOREIGN KEY по умолчанию, поэтому чистим
        # осиротевшие связи page_tags и неиспользуемые теги при старте.
        connection.execute(
            """DELETE FROM page_tags
               WHERE page_id NOT IN (SELECT id FROM pages)
                  OR tag_id NOT IN (SELECT id FROM tags)"""
        )
        connection.execute(
            "DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM page_tags)"
        )
        connection.commit()
    finally:
        connection.close()
