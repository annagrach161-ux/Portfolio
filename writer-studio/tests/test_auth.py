"""Тесты страниц входа, регистрации и защиты страниц (app.py)."""
import db
import seed_demo


def test_guest_is_redirected_to_login(client):
    assert client.get('/').headers['Location'].endswith('/login')
    assert client.get('/books').headers['Location'].endswith('/login')


def test_register_then_login_then_logout(client, post):
    r = post('/register', {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'})
    assert r.status_code == 302 and '/login?login=anna_g' in r.headers['Location']

    page = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'Учётная запись создана' in page and 'value="anna_g"' in page      # логин уже заполнен

    r = post('/login', {'login': 'anna_g', 'password': 'angel2013'})
    assert r.status_code == 302 and r.headers['Location'].endswith('/books')

    page = client.get('/books').get_data(as_text=True)
    assert 'Мои книги' in page and 'anna_g' in page

    assert post('/logout').headers['Location'].endswith('/login')
    assert client.get('/books').status_code == 302                            # после выхода снова закрыто


def test_register_shows_errors_next_to_fields(post):
    r = post('/register', {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2031'})
    assert r.status_code == 400 and 'Пароли не совпадают' in r.get_data(as_text=True)

    r = post('/register', {'login': 'anna_g', 'password': '123', 'password2': '123'})
    assert 'не короче 6 символов' in r.get_data(as_text=True)

    post('/register', {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'})
    r = post('/register', {'login': 'ANNA_G', 'password': 'angel2013', 'password2': 'angel2013'})
    assert 'уже существует' in r.get_data(as_text=True)


def test_login_with_wrong_password(post):
    post('/register', {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'})
    r = post('/login', {'login': 'anna_g', 'password': 'wrong'})
    page = r.get_data(as_text=True)
    assert r.status_code == 401 and 'Неверный логин или пароль' in page
    assert 'value="anna_g"' in page and 'wrong' not in page                   # логин остался, пароль очищен


def test_post_without_csrf_token_is_rejected(client):
    assert client.post('/login', data={'login': 'anna', 'password': 'x'}).status_code == 400


def test_demo_account_shows_filled_book(app, client, post):
    conn = db.connect(app.config['DB_PATH'])
    seed_demo.seed(conn, uploads=app.config['UPLOADS'])
    conn.close()
    post('/login', {'login': 'anna', 'password': 'angel2013'})
    page = client.get('/books').get_data(as_text=True)
    assert 'Fallen Angel' in page and 'В процессе' in page
    assert '0 %' in page and '0 из 5 готовы' in page and '7 700' not in page
    assert client.get('/uploads/fallen-angel-cover.jpg').status_code == 200
