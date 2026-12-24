"""Тесты правил работы с данными (db.py)."""
from datetime import date, datetime, timedelta

import pytest

import db

NOW = datetime(2026, 11, 7, 14, 5)


def test_register_and_login(conn):
    uid = db.register_user(conn, 'anna', 'angel2013', 'angel2013')
    assert db.check_login(conn, 'ANNA', 'angel2013') == uid          # регистр логина не важен
    row = conn.execute('SELECT password_hash, salt FROM users').fetchone()
    assert 'angel2013' not in row['password_hash']                    # пароль хранится только как хеш


@pytest.mark.parametrize('login, p1, p2, field', [
    ('an', 'secret1', 'secret1', 'login'),            # слишком короткий логин
    ('анна', 'secret1', 'secret1', 'login'),          # не латиница
    ('maria', '12345', '12345', 'password'),          # пароль короче 6 символов
    ('maria', 'secret1', 'secret2', 'password2'),     # пароли не совпадают
])
def test_register_rejects_bad_data(conn, login, p1, p2, field):
    with pytest.raises(db.AuthError) as e:
        db.register_user(conn, login, p1, p2)
    assert e.value.field == field
    assert conn.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0


def test_register_rejects_taken_login(conn):
    db.register_user(conn, 'anna', 'secret1', 'secret1')
    with pytest.raises(db.AuthError, match='уже существует'):
        db.register_user(conn, 'Anna', 'secret2', 'secret2')


def test_login_error_is_the_same_for_wrong_login_and_password(conn):
    db.register_user(conn, 'anna', 'secret1', 'secret1')
    with pytest.raises(db.AuthError) as wrong_password:
        db.check_login(conn, 'anna', 'nope')
    with pytest.raises(db.AuthError) as wrong_login:
        db.check_login(conn, 'nobody', 'secret1')
    assert str(wrong_password.value) == str(wrong_login.value) == 'Неверный логин или пароль'


def test_create_book_creates_chapter_one(conn):
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    book_id = db.create_book(conn, uid, 'Fallen Angel', 'Описание', 15000, date(2027, 3, 1), today=NOW.date())
    chapters = db.list_chapters(conn, book_id, NOW)
    assert [(c['number'], c['title'], c['status']) for c in chapters] == [(1, 'Глава 1', 'не начата')]


def test_create_book_with_text_file(conn, tmp_path):
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    f = tmp_path / 'Глава I.txt'
    f.write_text('Зима – моё любимое время года, кто-то сказал по-русски.', encoding='utf-8')
    book_id = db.create_book(conn, uid, 'Книга', None, 100, date(2027, 3, 1), first_chapter_file=f, today=NOW.date())
    ch = db.list_chapters(conn, book_id, NOW)[0]
    assert ch['text_file'] == 'Глава I.txt' and ch['words'] == 8 and ch['status'] == 'пишется'


@pytest.mark.parametrize('title, target, deadline, field', [
    ('', 15000, '2027-03-01', 'title'),
    ('Книга', 0, '2027-03-01', 'target_words'),
    ('Книга', 'много', '2027-03-01', 'target_words'),
    ('Книга', 15000, '2026-09-01', 'deadline'),       # дата в прошлом
    ('Книга', 15000, '', 'deadline'),
])
def test_create_book_validation(conn, title, target, deadline, field):
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    with pytest.raises(db.FormError) as e:
        db.create_book(conn, uid, title, None, target, deadline, today=NOW.date())
    assert e.value.field == field
    assert conn.execute('SELECT COUNT(*) FROM projects').fetchone()[0] == 0


def test_book_status_pauses_after_three_months():
    assert db.book_status('2026-11-07 14:05:00', NOW) == 'в процессе'
    assert db.book_status('2026-08-08 10:00:00', NOW) == 'в процессе'       # 3 месяца ещё не прошло
    assert db.book_status('2026-08-02 10:00:00', NOW) == 'приостановлено'


def test_chapter_status_rules():
    old = db.now_str(NOW - timedelta(days=21))
    recent = db.now_str(NOW - timedelta(days=2))
    assert db.chapter_status(0, 3000, None, NOW) == 'не начата'
    assert db.chapter_status(1240, 3000, recent, NOW) == 'пишется'
    assert db.chapter_status(420, 3000, old, NOW) == 'заморожена'
    assert db.chapter_status(3040, 3000, old, NOW) == 'готова'               # план выполнен – важнее давности


def test_legacy_entries_and_stale_counters_do_not_count_as_text(conn):
    user_id = db.register_user(conn, 'anna', 'secret1', 'secret1')
    book_id = db.create_book(conn, user_id, 'Книга', None, 100, date(2027, 3, 1), today=NOW.date())
    chapter_id = db.list_chapters(conn, book_id)[0]['id']
    with conn:
        conn.execute(
            'INSERT INTO writing_sessions(chapter_id,created_at,words_added) VALUES (?,?,?)',
            (chapter_id, db.now_str(NOW), 7700),
        )
        conn.execute('UPDATE chapters SET text_words = 9000 WHERE id = ?', (chapter_id,))
    assert db.chapter_words(conn, chapter_id) == 0
    assert db.list_chapters(conn, book_id)[0]['status'] == 'не начата'
    assert db.list_books(conn, user_id)[0]['percent'] == 0
    with conn:
        conn.execute('UPDATE chapters SET text = ? WHERE id = ?', ('Один два слова', chapter_id))
    assert db.get_chapter(conn, book_id, chapter_id)['text_words'] == 3
    assert db.list_chapters(conn, book_id)[0]['words'] == 3
    assert db.chapter_words(conn, chapter_id) == 3
    assert db.list_books(conn, user_id)[0]['words'] == 3
    # Не теряем старую историю при переходе на новую версию.
    assert conn.execute('SELECT words_added FROM writing_sessions').fetchone()[0] == 7700


def test_books_of_other_users_are_not_visible(conn):
    anna = db.register_user(conn, 'anna', 'secret1', 'secret1')
    maria = db.register_user(conn, 'maria', 'secret1', 'secret1')
    book_id = db.create_book(conn, anna, 'Книга Анны', None, 1000, date(2027, 3, 1), today=NOW.date())
    assert db.list_books(conn, maria) == []
    assert db.get_book(conn, maria, book_id) is None


def test_deleting_book_removes_its_chapters(conn):
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    book_id = db.create_book(conn, uid, 'Книга', None, 1000, date(2027, 3, 1), today=NOW.date())
    db.delete_book(conn, uid, book_id)
    assert conn.execute('SELECT COUNT(*) FROM chapters').fetchone()[0] == 0


@pytest.mark.parametrize('raw', [
    'Зима\nснег'.encode('utf-8'),
    b'\xef\xbb\xbf' + 'Зима\nснег'.encode('utf-8'),            # UTF-8 с меткой
    'Зима\nснег'.encode('cp1251'),                              # Windows-1251
    'Зима\nснег'.encode('utf-16'),                              # «Юникод» в Блокноте (с меткой BOM)
    b'\xfe\xff' + 'Зима\nснег'.encode('utf-16-be'),
    'Зима\r\nснег'.encode('utf-8'),                             # переносы строк Windows
    'Зима\rснег'.encode('utf-8'),
])
def test_read_text_file_encodings_and_newlines(tmp_path, raw):
    f = tmp_path / 'глава.txt'
    f.write_bytes(raw)
    assert db.read_text_file(f) == 'Зима\nснег'
    assert db.count_words(db.read_text_file(f)) == 2


def test_read_text_file_rejects_unreadable_and_foreign_files(tmp_path):
    bad = tmp_path / 'bad.txt'
    bad.write_bytes(b'\x98\x98')                                # байт, которого нет ни в UTF-8, ни в Windows-1251
    with pytest.raises(db.FormError) as e:
        db.read_text_file(bad)
    assert e.value.field == 'text_file'
    pdf = tmp_path / 'a.pdf'
    pdf.write_bytes(b'%PDF')
    with pytest.raises(db.FormError):
        db.read_text_file(pdf)
