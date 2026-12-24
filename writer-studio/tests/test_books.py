"""Тесты страницы «Мои книги»: создание книги (с обложкой и текстом) и удаление."""
import io
from datetime import date, timedelta
from pathlib import Path

import db

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()
USER = {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'}


def login(post):
    post('/register', USER)
    post('/login', USER)


def book_data(**extra):
    return {'title': 'Fallen Angel', 'description': 'О чём книга', 'target_words': '15000', 'deadline': NEXT_YEAR, **extra}


def test_new_book_page_requires_login(client):
    assert client.get('/books/new').headers['Location'].endswith('/login')


def test_create_book_makes_chapter_one(app, client, post):
    login(post)
    r = post('/books/new', book_data())
    assert r.status_code == 302
    page = client.get('/books').get_data(as_text=True)
    assert 'Fallen Angel' in page and 'О чём книга' in page and 'В процессе' in page
    assert 'Глава 1' in page                                      # сообщение о созданной главе
    conn = db.connect(app.config['DB_PATH'])
    assert [r['title'] for r in conn.execute('SELECT title FROM chapters')] == ['Глава 1']
    conn.close()


def test_create_book_with_cover_and_text_file(app, client, post):
    login(post)
    text = 'Зима – моё любимое время года.'.encode('utf-8')
    r = post('/books/new', book_data(cover=(io.BytesIO(PNG), 'cover.png'),
                                     text_file=(io.BytesIO(text), 'Глава I.txt')),
             content_type='multipart/form-data')
    assert r.status_code == 302 and r.headers['Location'].endswith('/books/1/chapters')   # сразу открывается «Глава 1» с текстом
    conn = db.connect(app.config['DB_PATH'])
    book = conn.execute('SELECT cover_path FROM projects').fetchone()
    chapter = conn.execute('SELECT text, text_file, text_words FROM chapters').fetchone()
    conn.close()
    assert (Path(app.config['UPLOADS']) / book['cover_path']).exists()           # обложка лежит в uploads
    assert client.get('/uploads/' + book['cover_path']).status_code == 200
    assert chapter['text_file'] == 'Глава I.txt' and chapter['text_words'] == 5  # текст попал в «Главу 1»
    page = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'из файла «Глава I.txt»' in page and 'Зима – моё любимое время года.' in page


def test_all_field_errors_are_shown_at_once(app, post):
    login(post)
    r = post('/books/new', {'title': '', 'description': '', 'target_words': '0', 'deadline': '2020-01-01'})
    page = r.get_data(as_text=True)
    assert r.status_code == 400
    assert 'Введите название книги' in page and 'Должно быть больше нуля' in page and 'Дата не может быть в прошлом' in page
    conn = db.connect(app.config['DB_PATH'])
    assert conn.execute('SELECT COUNT(*) FROM projects').fetchone()[0] == 0
    conn.close()


def test_wrong_file_types_are_rejected(app, post):
    login(post)
    r = post('/books/new', book_data(cover=(io.BytesIO(b'not an image'), 'cover.png')), content_type='multipart/form-data')
    assert r.status_code == 400 and 'PNG или JPG' in r.get_data(as_text=True)
    r = post('/books/new', book_data(text_file=(io.BytesIO(b'%PDF'), 'chapter.pdf')), content_type='multipart/form-data')
    assert r.status_code == 400 and 'Файл не является корректным PDF.' in r.get_data(as_text=True)
    conn = db.connect(app.config['DB_PATH'])
    assert conn.execute('SELECT COUNT(*) FROM projects').fetchone()[0] == 0
    conn.close()
    uploads = Path(app.config['UPLOADS'])
    assert not uploads.exists() or not list(uploads.iterdir())                    # лишних файлов не осталось


def test_delete_book_removes_data_and_cover(app, client, post):
    login(post)
    post('/books/new', book_data(cover=(io.BytesIO(PNG), 'cover.png')), content_type='multipart/form-data')
    conn = db.connect(app.config['DB_PATH'])
    book = conn.execute('SELECT id, cover_path FROM projects').fetchone()
    conn.close()
    r = post(f'/books/{book["id"]}/delete')
    assert r.status_code == 302
    assert 'Книг пока нет' in client.get('/books').get_data(as_text=True)
    assert not (Path(app.config['UPLOADS']) / book['cover_path']).exists()


def test_cannot_delete_someone_elses_book(app, client, post):
    login(post)
    post('/books/new', book_data())
    post('/logout')
    other = {'login': 'maria', 'password': 'secret1', 'password2': 'secret1'}
    post('/register', other)
    post('/login', other)
    post('/books/1/delete')
    conn = db.connect(app.config['DB_PATH'])
    assert conn.execute('SELECT COUNT(*) FROM projects').fetchone()[0] == 1       # книга на месте
    conn.close()
