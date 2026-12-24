import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else BASE_DIR

DEFAULT_DB = DATA_DIR / 'instance' / 'writer_studio.db'

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    login         TEXT    NOT NULL UNIQUE COLLATE NOCASE,    -- Anna и anna – один логин
    password_hash TEXT    NOT NULL,
    salt          TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id           INTEGER  PRIMARY KEY,
    user_id      INTEGER  NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title        TEXT     NOT NULL CHECK (length(trim(title)) > 0),
    description  TEXT,
    target_words INTEGER  NOT NULL CHECK (target_words > 0),  -- планируемое количество слов
    deadline     DATE     NOT NULL,                           -- планируемая дата окончания, 'ГГГГ-ММ-ДД'
    cover_path   TEXT,                                        -- имя файла обложки в папке uploads
    updated_at   DATETIME NOT NULL DEFAULT (datetime('now', 'localtime'))  -- по нему считается статус книги
);

CREATE TABLE IF NOT EXISTS characters (
    id             INTEGER PRIMARY KEY,
    project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name           TEXT    NOT NULL,
    role           TEXT    NOT NULL CHECK (role IN ('главный', 'второстепенный', 'антагонист', 'эпизодический')),
    appearance     TEXT, personality TEXT, motivation TEXT, goal TEXT,
    inner_conflict TEXT, arc TEXT, abilities TEXT,
    portrait_path  TEXT,                                      -- имя файла изображения в папке uploads
    UNIQUE (project_id, name)
    -- NOCASE в SQLite понимает только латиницу: «Анна» и «анна» сравнивайте в коде через casefold()
);

CREATE TABLE IF NOT EXISTS chapters (
    id           INTEGER PRIMARY KEY,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    number       INTEGER NOT NULL,
    title        TEXT    NOT NULL,
    plan         TEXT,                                        -- «Что должно произойти»
    purpose      TEXT,                                        -- «Роль в сюжете»
    target_words INTEGER CHECK (target_words > 0),            -- планируемый объём главы
    text         TEXT,                                        -- текст из загруженного файла
    text_file    TEXT,                                        -- имя загруженного файла
    text_words   INTEGER NOT NULL DEFAULT 0 CHECK (text_words >= 0),
    UNIQUE (project_id, number)
);

CREATE TABLE IF NOT EXISTS chapter_documents (
    chapter_id INTEGER PRIMARY KEY REFERENCES chapters(id) ON DELETE CASCADE,
    markup TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS reset_chapter_format AFTER UPDATE OF text ON chapters
BEGIN
    DELETE FROM chapter_documents WHERE chapter_id = NEW.id;
END;

-- Исходные страницы не участвуют в подсчёте слов и удаляются вместе с главой.
CREATE TABLE IF NOT EXISTS chapter_pdf_originals (
    chapter_id INTEGER PRIMARY KEY REFERENCES chapters(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS scenes (
    id          INTEGER PRIMARY KEY,
    chapter_id  INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    order_num   INTEGER NOT NULL,
    description TEXT    NOT NULL CHECK (length(description) BETWEEN 1 AND 500),
    location    TEXT
);

CREATE TABLE IF NOT EXISTS scene_characters (
    scene_id     INTEGER NOT NULL REFERENCES scenes(id) ON DELETE CASCADE,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    PRIMARY KEY (scene_id, character_id)
);

-- Журнал старых версий: сохраняем для совместимости, не считаем как слова рукописи.
CREATE TABLE IF NOT EXISTS writing_sessions (
    id          INTEGER  PRIMARY KEY,
    chapter_id  INTEGER  NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    created_at  DATETIME NOT NULL DEFAULT (datetime('now', 'localtime')),
    words_added INTEGER  NOT NULL CHECK (words_added BETWEEN 1 AND 50000)
);
"""


class FormError(Exception):
    """Ошибка проверки данных. Текст показывается пользователю как есть;
    field – имя поля формы, у которого его вывести (None – общая ошибка формы)."""

    # Связывает описание ошибки с полем
    # формы для вывода при проверке.
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field = field


# Открывает базу; при первом
# запуске создаёт файл и все
# таблицы.
def connect(path=None):
    # files использует FormError из этого модуля, поэтому импорт нужен после загрузки модуля.
    from .files import count_words

    path = Path(path or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    database_connection = sqlite3.connect(path)
    database_connection.row_factory = sqlite3.Row
    # Одна формула для списков глав и книг: считаем в SQL, не выдавая полную рукопись.
    database_connection.create_function('manuscript_word_count', 1, count_words, deterministic=True)
    database_connection.execute(
        'PRAGMA foreign_keys = ON'
    )  # в SQLite внешние ключи включаются на каждом подключении
    database_connection.executescript(SCHEMA)
    return database_connection


# Преобразует переданный момент или
# текущее локальное время в строку
# SQLite.
def now_str(moment=None):
    return (moment or datetime.now()).strftime('%Y-%m-%d %H:%M:%S')


# Преобразует дату SQLite в объект
# времени для вычисления статусов.
def parse_dt(value):
    if isinstance(value, datetime):
        return value
    return datetime.strptime(value[:19], '%Y-%m-%d %H:%M:%S')


# Отметить, что книгу только что редактировали (вызывать
# при любом изменении книги, глав, сцен, персонажей).
def touch_book(database_connection, book_id, moment=None):
    database_connection.execute(
        'UPDATE projects SET updated_at = ? WHERE id = ?', (now_str(moment), book_id)
    )
