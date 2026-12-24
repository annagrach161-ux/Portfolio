"""Проверки планирования сцен, участников, порядка и поиска персонажей."""
from datetime import date, timedelta
import db

USER = {'login': 'writer', 'password': 'secret1', 'password2': 'secret1'}
DEADLINE = (date.today() + timedelta(days=100)).isoformat()


def setup_book(post):
    post('/register', USER); post('/login', USER)
    post('/books/new', {'title': 'Роман', 'description': '', 'target_words': '1000', 'deadline': DEADLINE})
    post('/books/1/characters/new', {'name': 'Анна', 'role': 'главный'})
    post('/books/1/characters/new', {'name': 'Милана', 'role': 'второстепенный'})


def test_create_edit_scene_with_characters_and_reorder(app, client, post):
    setup_book(post)
    r = post('/books/1/chapters/1/scenes/new', {'description': 'Анна встречает Милану.', 'location': 'Школа',
                                                 'characters': ['1', '2']})
    assert r.status_code == 302
    r = post('/books/1/chapters/1/scenes/new', {'description': 'Анна возвращается домой.', 'location': 'Дом',
                                                 'characters': ['1']})
    assert r.status_code == 302
    page = client.get('/books/1/chapters/1/scenes').get_data(as_text=True)
    assert 'Анна встречает Милану.' in page and 'Милана' in page and 'Школа' in page
    post('/books/1/chapters/1/scenes/2/move/up')
    conn = db.connect(app.config['DB_PATH'])
    scenes = db.list_scenes(conn, 1)
    assert [s['description'] for s in scenes] == ['Анна возвращается домой.', 'Анна встречает Милану.']
    conn.close()
    post('/books/1/chapters/1/scenes/1/edit', {'description': 'Анна возвращается в школу.', 'location': 'Улица',
                                               'characters': ['2']})
    page = client.get('/books/1/chapters/1/scenes').get_data(as_text=True)
    assert 'Анна возвращается в школу.' in page and 'Улица' in page


def test_scene_validation_and_delete(client, post):
    setup_book(post)
    r = post('/books/1/chapters/1/scenes/new', {'description': '', 'location': '', 'characters': ['1']})
    assert r.status_code == 400 and 'Опишите, что происходит' in r.get_data(as_text=True)
    post('/books/1/chapters/1/scenes/new', {'description': 'Сцена', 'location': ''})
    r = post('/books/1/chapters/1/scenes/1/delete')
    assert r.status_code == 302
    assert 'В этой главе пока нет сцен' in client.get('/books/1/chapters/1/scenes').get_data(as_text=True)


def test_search_character_in_scenes(client, post):
    setup_book(post)
    post('/books/1/chapters/1/scenes/new', {'description': 'Милана входит в класс.', 'location': 'Класс',
                                             'characters': ['2']})
    page = client.get('/books/1/scenes/search?q=Милана').get_data(as_text=True)
    assert 'Найдено сцен: 1' in page and 'Милана входит в класс.' in page
    assert 'Найдено сцен: 0' in client.get('/books/1/scenes/search?q=Нет').get_data(as_text=True)


def test_scene_routes_are_private(client, post):
    assert client.get('/books/1/chapters/1/scenes').headers['Location'].endswith('/login')
    setup_book(post)
    post('/logout')
    post('/register', {'login': 'other', 'password': 'secret1', 'password2': 'secret1'})
    post('/login', {'login': 'other', 'password': 'secret1'})
    assert client.get('/books/1/chapters/1/scenes').status_code == 404
