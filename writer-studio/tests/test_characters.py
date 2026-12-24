"""Тесты вкладки «Персонажи»."""
import io
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import db
import seed_demo

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()
USER = {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'}


def login_with_book(post):
    post('/register', USER)
    post('/login', USER)
    post('/books/new', {'title': 'Книга', 'description': '', 'target_words': '1000', 'deadline': NEXT_YEAR})
    return 1


def character(**extra):
    return {'name': 'Милана Иванова', 'role': 'главный', 'appearance': 'Шестиклассница', **extra}


def test_empty_book_invites_to_add_first_character(client, post):
    book = login_with_book(post)
    assert 'Добавьте первого персонажа' in client.get(f'/books/{book}/characters').get_data(as_text=True)


def test_create_edit_and_delete_character(app, client, post):
    book = login_with_book(post)
    r = post(f'/books/{book}/characters/new', character(portrait=(io.BytesIO(PNG), 'm.png')),
             content_type='multipart/form-data')
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/books/{book}/characters/1')
    page = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'Милана Иванова' in page and 'Шестиклассница' in page
    assert 'Заменить изображение' in client.get(f'/books/{book}/characters/1/edit').get_data(as_text=True)

    conn = db.connect(app.config['DB_PATH'])
    portrait = conn.execute('SELECT portrait_path FROM characters').fetchone()[0]
    conn.close()
    assert (Path(app.config['UPLOADS']) / portrait).exists()

    r = post(f'/books/{book}/characters/1/edit', character(goal='Вырасти', abilities='рисование, упрямство'))
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/books/{book}/characters/1')   # после сохранения – снова просмотр
    page = client.get(f'/books/{book}/characters/1').get_data(as_text=True)
    assert 'Вырасти' in page and '<li>рисование</li>' in page and '<li>упрямство</li>' in page

    post(f'/books/{book}/characters/1/delete')
    assert 'Добавьте первого персонажа' in client.get(f'/books/{book}/characters').get_data(as_text=True)
    assert not (Path(app.config['UPLOADS']) / portrait).exists()      # изображение удалено вместе с анкетой


def test_name_is_required_and_unique_ignoring_case(post):
    book = login_with_book(post)
    r = post(f'/books/{book}/characters/new', character(name=''))
    assert r.status_code == 400 and 'Введите имя персонажа' in r.get_data(as_text=True)
    post(f'/books/{book}/characters/new', character())
    r = post(f'/books/{book}/characters/new', character(name='милана иванова'))
    assert r.status_code == 400 and 'уже есть в книге' in r.get_data(as_text=True)


def test_portrait_must_be_an_image(post):
    book = login_with_book(post)
    r = post(f'/books/{book}/characters/new', character(portrait=(io.BytesIO(b'text'), 'file.txt')),
             content_type='multipart/form-data')
    assert r.status_code == 400 and 'PNG или JPG' in r.get_data(as_text=True)


def test_search_and_role_filter_on_demo_data(app, client, post):
    conn = db.connect(app.config['DB_PATH'])
    seed_demo.seed(conn, uploads=app.config['UPLOADS'])
    conn.close()
    post('/login', {'login': 'anna', 'password': 'angel2013'})

    page = client.get('/books/1/characters').get_data(as_text=True)
    assert page.index('Анна Морозова') < page.index('Анаиэль') < page.index('Вадим')   # главные, антагонисты, остальные

    page = client.get('/books/1/characters?q=ми').get_data(as_text=True)                # без учёта регистра
    assert 'Найдено: 2' in page and 'Милана Иванова' in page and 'Микаэль' in page and 'Ксюша' not in page

    page = client.get('/books/1/characters?role=антагонист').get_data(as_text=True)
    assert 'Найдено: 2' in page and 'Анаиэль' in page and 'Кален' not in page

    assert 'Персонажи не найдены' in client.get('/books/1/characters?q=Зоя').get_data(as_text=True)

    anna = client.get('/books/1/characters/1').get_data(as_text=True)
    assert 'Магия крови' in anna and 'anna-morozova.jpg' in anna


def test_characters_of_another_user_are_hidden(client, post):
    book = login_with_book(post)
    post(f'/books/{book}/characters/new', character())
    post('/logout')
    other = {'login': 'maria', 'password': 'secret1', 'password2': 'secret1'}
    post('/register', other)
    post('/login', other)
    assert client.get(f'/books/{book}/characters').status_code == 404
    assert client.get(f'/books/{book}/characters/1').status_code == 404


# ---------------------------------------------------------------- версия 5: просмотр, «Редактировать», кнопки внизу
def login_with_character(post, **extra):
    book = login_with_book(post)
    post(f'/books/{book}/characters/new', character(goal='Вырасти', abilities='рисование, упрямство', **extra))
    return book


def test_sheet_opens_read_only_with_edit_button(client, post):
    book = login_with_character(post)
    page = client.get(f'/books/{book}/characters/1').get_data(as_text=True)
    assert 'Вырасти' in page and '<li>рисование</li>' in page and 'Не заполнено' in page   # пустые поля подписаны
    assert f'href="/books/{book}/characters/1/edit"' in page and 'Редактировать' in page
    # в просмотре нет ни полей ввода, ни «Сохранить», ни «Удалить»
    assert '<textarea' not in page and 'name="name"' not in page and 'type="file"' not in page
    assert 'Сохранить' not in page and 'delete-character' not in page


def test_edit_page_has_form_and_buttons_at_the_bottom(client, post):
    book = login_with_character(post)
    page = client.get(f'/books/{book}/characters/1/edit').get_data(as_text=True)
    assert 'name="name"' in page and 'Редактирование анкеты' in page and 'data-save-only' in page
    last_field = page.rindex('id="abilities"')
    assert page.index('<div class="sheet__foot">') > last_field      # кнопки после всех полей
    assert page.index('Сохранить') > last_field and page.index('data-open="delete-character"') > last_field
    head = page[:page.index('id="name"')]                            # а в шапке анкеты кнопок нет
    assert 'Сохранить' not in head and 'data-open="delete-character"' not in head
    assert f'href="/books/{book}/characters/1"' in page[page.index('sheet__foot'):]    # «Отмена» ведёт обратно в просмотр


def test_new_character_form_buttons_at_the_bottom(client, post):
    book = login_with_book(post)
    page = client.get(f'/books/{book}/characters/new').get_data(as_text=True)
    assert 'data-save-only' in page and 'Удалить' not in page         # у новой анкеты удалять нечего
    assert page.index('Сохранить') > page.rindex('id="abilities"') and 'Отмена' in page


def test_nothing_changes_until_save_is_posted(client, post):
    book = login_with_character(post)
    client.get(f'/books/{book}/characters/1/edit?name=Зоя&goal=Другое')          # открыть форму ничего не меняет
    assert post(f'/books/{book}/characters/1', {'name': 'Зоя'}).status_code == 405      # адрес просмотра изменений не принимает
    page = client.get(f'/books/{book}/characters/1').get_data(as_text=True)
    assert 'Милана Иванова' in page and 'Вырасти' in page and 'Зоя' not in page


def test_invalid_save_stays_in_edit_mode_and_keeps_text(client, post):
    book = login_with_character(post)
    r = post(f'/books/{book}/characters/1/edit', character(name='', goal='Новая цель'))
    page = r.get_data(as_text=True)
    assert r.status_code == 400 and 'Введите имя персонажа' in page and 'Новая цель' in page and 'name="name"' in page
    assert 'Вырасти' in client.get(f'/books/{book}/characters/1').get_data(as_text=True)    # в базе осталось прежнее


def test_filters_survive_edit_and_save(client, post):
    book = login_with_character(post)
    page = client.get(f'/books/{book}/characters/1?q=Ми&role=главный').get_data(as_text=True)
    assert f'/books/{book}/characters/1/edit?q={quote("Ми")}&amp;role={quote("главный")}' in page   # «Редактировать» помнит поиск и фильтр
    assert 'class="pill is-active" aria-current="true">Главные' in page
    r = post(f'/books/{book}/characters/1/edit?q=Ми&role=главный', character(goal='Ещё'))
    assert r.status_code == 302 and 'q=' in r.headers['Location'] and 'role=' in r.headers['Location']


def test_another_user_cannot_open_edit_page(client, post):
    book = login_with_character(post)
    post('/logout')
    other = {'login': 'maria', 'password': 'secret1', 'password2': 'secret1'}
    post('/register', other)
    post('/login', other)
    assert client.get(f'/books/{book}/characters/1/edit').status_code == 404
    assert post(f'/books/{book}/characters/1/edit', character(name='Взлом')).status_code == 404


def test_enter_is_blocked_only_on_forms_that_save(client, post):
    """Форма с data-save-only отправляется только кнопкой; вход, регистрация и поиск работают как раньше."""
    book = login_with_character(post)
    for url in (f'/books/{book}/characters/new', f'/books/{book}/characters/1/edit', '/books/new',
                f'/books/{book}/chapters/new', f'/books/{book}/chapters/1/edit'):
        assert 'data-save-only' in client.get(url).get_data(as_text=True), url
    assert 'data-save-only' not in client.get(f'/books/{book}/characters/1').get_data(as_text=True)
    assert 'data-save-only' not in client.get(f'/books/{book}/progress').get_data(as_text=True)
    post('/logout')
    for url in ('/login', '/register'):
        assert 'data-save-only' not in client.get(url).get_data(as_text=True), url
    js = (Path(__file__).resolve().parent.parent / 'static' / 'js' / 'form-submit.js').read_text(encoding='utf-8')
    assert "'Enter'" in js and 'data-save-only' in js
