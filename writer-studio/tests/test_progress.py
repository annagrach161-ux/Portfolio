"""Тесты вкладки «Прогресс»."""
import io
from datetime import date, datetime, timedelta

import db
import seed_demo

NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()
USER = {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'}


def login_with_book(post, target='1000'):
    post('/register', USER)
    post('/login', USER)
    post('/books/new', {'title': 'Книга', 'description': '', 'target_words': target, 'deadline': NEXT_YEAR})
    return 1


def test_progress_formulas(conn):
    """P = min(100; W / T · 100),  v* = ⌈(T − W) / d⌉ – пример из отчёта: 7 700 из 15 000, 114 дней → 51 % и 65 слов в день."""
    now = datetime(2026, 11, 7, 14, 5)
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    book_id = db.create_book(conn, uid, 'Книга', None, 15000, date(2027, 3, 1), today=now.date())
    chapter = db.list_chapters(conn, book_id)[0]['id']
    text = 'слово ' * 7700
    db.save_chapter(conn, book_id, 'Глава 1', None, chapter, document=(f'<p>{text}</p>', text, None))
    p = db.book_progress(conn, db.get_book(conn, uid, book_id), now)
    assert (p['words'], p['percent'], p['days_left'], p['left'], p['per_day'], p['state']) == (7700, 51, 114, 7300, 65, 'go')


def test_progress_states(conn):
    now = datetime(2026, 11, 7, 14, 5)
    uid = db.register_user(conn, 'anna', 'secret1', 'secret1')
    book_id = db.create_book(conn, uid, 'Книга', None, 1000, date(2026, 11, 20), today=now.date())
    book = db.get_book(conn, uid, book_id)
    chapter = db.list_chapters(conn, book_id)[0]['id']
    assert db.book_progress(conn, book, now)['state'] == 'empty'
    text = 'слово ' * 400
    db.save_chapter(conn, book_id, 'Глава 1', None, chapter, document=(f'<p>{text}</p>', text, None))
    assert db.book_progress(conn, book, datetime(2026, 12, 1))['state'] == 'late'      # дедлайн прошёл
    text = 'слово ' * 1100
    db.save_chapter(conn, book_id, 'Глава 1', None, chapter, document=(f'<p>{text}</p>', text, None))
    p = db.book_progress(conn, book, now)
    assert p['state'] == 'done' and p['percent'] == 100                                # больше 100 % не бывает


def test_empty_book_shows_hint(client, post):
    book = login_with_book(post)
    page = client.get(f'/books/{book}/progress').get_data(as_text=True)
    assert 'Слов пока нет' in page and '0 %' in page and 'Глава 1' in page


def test_saved_manuscript_updates_progress_and_clearing_returns_to_zero(client, post):
    book_id = login_with_book(post, target='8')
    endpoint = f'/books/{book_id}/chapters/1/edit'
    response = post(endpoint, {
        'title': 'Глава', 'plan': 'Это план, а не рукопись',
        'manuscript': '<p>Зима <b>близко</b>.</p><p>Ветер стих.</p>',
    })
    assert response.status_code == 302
    page = client.get(f'/books/{book_id}/progress').get_data(as_text=True)
    assert '50 %' in page and '4 из 8 слов' in page and 'текст сохранён в редакторе' in page
    reading = client.get(f'/books/{book_id}/chapters/1').get_data(as_text=True)
    assert '4 слова' in reading
    assert post(endpoint, {'title': 'Глава', 'manuscript': '<p><br></p>'}).status_code == 302
    assert '0 из 8 слов' in client.get(f'/books/{book_id}/progress').get_data(as_text=True)


def test_scenes_and_old_manual_entry_endpoint_do_not_add_words(client, post):
    book_id = login_with_book(post)
    response = post(f'/books/{book_id}/chapters/1/scenes/new', {'description': 'Описание сцены'})
    assert response.status_code == 302
    assert post(f'/books/{book_id}/chapters/1/words', {'words': '250'}).status_code == 404
    page = client.get(f'/books/{book_id}/progress').get_data(as_text=True)
    assert 'Слов пока нет' in page and '0 %' in page and 'placeholder="+ слов"' not in page


def test_add_and_edit_chapter(client, post):
    book = login_with_book(post)
    text = 'раз два три четыре пять'.encode('utf-8')
    r = post(f'/books/{book}/chapters/new', {'title': '', 'target_words': '5',
                                             'text_file': (io.BytesIO(text), 'глава.txt')},
             content_type='multipart/form-data')
    assert r.status_code == 302
    page = client.get(f'/books/{book}/progress').get_data(as_text=True)
    assert 'Глава 2' in page and 'Готова' in page and 'текст из файла «глава.txt»' in page    # 5 слов из 5

    post(f'/books/{book}/chapters/1/edit', {'title': 'Ангел-хранитель', 'target_words': '3000'})
    page = client.get(f'/books/{book}/progress').get_data(as_text=True)
    assert 'Ангел-хранитель' in page and '3 000' in page

    r = post(f'/books/{book}/chapters/1/edit', {'title': 'Глава', 'target_words': '-5'})
    assert r.status_code == 400 and 'Должно быть больше нуля' in r.get_data(as_text=True)


def test_demo_book_progress_page(app, client, post):
    conn = db.connect(app.config['DB_PATH'])
    seed_demo.seed(conn, uploads=app.config['UPLOADS'])
    conn.close()
    post('/login', {'login': 'anna', 'password': 'angel2013'})
    page = client.get('/books/1/progress').get_data(as_text=True)
    assert '0 %' in page and '0 из 15 000 слов' in page
    assert '7 700' not in page and page.count('>Не начата<') == 5
    with db.connect(app.config['DB_PATH']) as database_connection:
        assert database_connection.execute('SELECT count(*) FROM writing_sessions').fetchone()[0] == 0
    database_connection.close()


def test_progress_of_another_user_is_hidden(client, post):
    book = login_with_book(post)
    post('/logout')
    other = {'login': 'maria', 'password': 'secret1', 'password2': 'secret1'}
    post('/register', other)
    post('/login', other)
    assert client.get(f'/books/{book}/progress').status_code == 404
    assert post(f'/books/{book}/chapters/1/words', {'words': '10'}).status_code == 404
