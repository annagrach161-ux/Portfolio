"""Интеграционные тесты сохранения и удаления книги в SQLite."""

from datetime import date
import sqlite3

import pytest

import db


TEST_DATE = date(2026, 12, 6)
BOOK_DEADLINE = date(2027, 1, 31)


def create_book_with_scene(database_connection, author_id, book_title):
    """Создаёт книгу с первой главой, текстом, сценой и её участником."""
    book_id = db.create_book(
        database_connection, author_id, book_title, None, 1000, BOOK_DEADLINE,
        today=TEST_DATE,
    )
    first_chapter_id = db.list_chapters(database_connection, book_id)[0]['id']
    db.save_chapter(
        database_connection, book_id, 'Глава 1', None, first_chapter_id,
        document=('<p><b>Текст главы</b></p>', 'Текст главы', None),
    )
    character_id = db.save_character(
        database_connection, book_id, {'name': 'Герой', 'role': 'главный'},
    )
    scene_id = db.save_scene(
        database_connection, book_id, first_chapter_id, 'Герой открывает дверь',
        character_ids=[character_id],
    )
    return book_id, first_chapter_id, scene_id, character_id


def test_delete_book_cascades_only_to_its_own_records(conn):
    author_id = db.register_user(conn, 'book_author', 'test-pass', 'test-pass')
    removed_book_id, _, _, _ = create_book_with_scene(conn, author_id, 'Удаляемая книга')
    kept_book_id, kept_chapter_id, kept_scene_id, kept_character_id = (
        create_book_with_scene(conn, author_id, 'Другая книга')
    )

    db.delete_book(conn, author_id, removed_book_id)

    # Проверяем все связанные таблицы, в том числе таблицу участников сцены.
    # В каждой остаются только записи второй книги того же автора.
    assert [tuple(row) for row in conn.execute('SELECT id FROM projects')] == [(kept_book_id,)]
    assert [tuple(row) for row in conn.execute('SELECT id FROM chapters')] == [(kept_chapter_id,)]
    assert [
        tuple(row) for row in conn.execute('SELECT chapter_id FROM chapter_documents')
    ] == [(kept_chapter_id,)]
    assert [tuple(row) for row in conn.execute('SELECT id FROM scenes')] == [(kept_scene_id,)]
    assert [tuple(row) for row in conn.execute('SELECT id FROM characters')] == [(kept_character_id,)]
    assert [
        tuple(row) for row in conn.execute('SELECT scene_id, character_id FROM scene_characters')
    ] == [(kept_scene_id, kept_character_id)]
    assert conn.execute('PRAGMA foreign_key_check').fetchall() == []


def test_create_book_rolls_back_if_first_chapter_cannot_be_inserted(conn):
    author_id = db.register_user(conn, 'book_author', 'test-pass', 'test-pass')
    # Только в тестовой БД вызываем сбой именно на второй записи,
    # чтобы проверить откат уже выполненной вставки книги.
    conn.execute("""
        CREATE TEMP TRIGGER reject_test_chapter
        BEFORE INSERT ON chapters
        BEGIN
            SELECT RAISE(ABORT, 'test failure when inserting chapter');
        END
    """)

    with pytest.raises(sqlite3.IntegrityError, match='test failure when inserting chapter'):
        db.create_book(
            conn, author_id, 'Книга с ошибкой', None, 1000, BOOK_DEADLINE,
            today=TEST_DATE,
        )

    assert conn.execute('SELECT COUNT(*) FROM projects').fetchone()[0] == 0
    assert conn.execute('SELECT COUNT(*) FROM chapters').fetchone()[0] == 0
