"""Тесты вкладки «Главы»: текст загруженного файла виден на странице главы."""
import io
import zipfile
from datetime import date, timedelta

import db

NEXT_YEAR = (date.today() + timedelta(days=365)).isoformat()
USER = {'login': 'anna_g', 'password': 'angel2013', 'password2': 'angel2013'}
TEXT = 'Зима – моё любимое время года.\r\n\r\nАнна проснулась рано.\r\nЗа окном шёл снег.'
MULTIPART = {'content_type': 'multipart/form-data'}


def book_data(**extra):
    return {'title': 'Fallen Angel', 'description': '', 'target_words': '1000', 'deadline': NEXT_YEAR, **extra}


def login(post):
    post('/register', USER)
    post('/login', USER)


def create_book(post, text=TEXT, name='Глава I.txt', encoding='utf-8'):
    """Создаёт книгу; если задан text – вместе с файлом. Возвращает ответ на создание."""
    extra = {'text_file': (io.BytesIO(text.encode(encoding)), name)} if text is not None else {}
    return post('/books/new', book_data(**extra), **MULTIPART)


def docx_bytes(paragraphs):
    body = ''.join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paragraphs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                        f'<w:body>{body}</w:body></w:document>')
    return buf.getvalue()



def pdf_bytes():
    """Небольшой PDF с текстовым слоем; создаётся без дополнительной библиотеки для тестов."""
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        b'<< /Length 59 >>\nstream\nBT /F1 12 Tf 50 750 Td (Anna entered the room.) Tj ET\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    raw = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f'{number} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(raw)
    raw.extend(f'xref\n0 {len(objects)+1}\n'.encode())
    raw.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        raw.extend(f'{offset:010d} 00000 n \n'.encode())
    raw.extend(f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(raw)


def test_book_with_text_file_opens_chapter_with_its_text(client, post):
    login(post)
    r = create_book(post)
    assert r.status_code == 302 and r.headers['Location'].endswith('/books/1/chapters')
    page = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'Глава I' in page and 'Глава 1' in page                                 # глава создана
    assert '<p>Зима – моё любимое время года.</p>' in page and '<p>За окном шёл снег.</p>' in page   # её текст
    assert 'из файла «Глава I.txt»' in page and '12 слов в тексте' in page
    assert '«Глава 1» создана из файла «Глава I.txt»' in page                       # сообщение после создания
    assert page.count('<p>Зима') == 1 and '<p></p>' not in page                    # пустые строки – не абзацы


def test_book_without_file_goes_to_books_list_and_chapter_is_empty(client, post):
    login(post)
    r = create_book(post, text=None)
    assert r.status_code == 302 and r.headers['Location'].endswith('/books')
    page = client.get('/books/1/chapters').get_data(as_text=True)
    assert 'В этой главе пока нет текста' in page and 'текста пока нет' in page


def test_chapters_tab_lists_chapters_and_opens_the_chosen_one(client, post):
    login(post)
    create_book(post)
    post('/books/1/chapters/new', {'title': 'Второй день', 'target_words': '500',
                                   'text_file': (io.BytesIO('Утро второго дня.'.encode()), 'день2.txt')}, **MULTIPART)
    page = client.get('/books/1/chapters').get_data(as_text=True)
    assert 'Второй день' in page and 'Глава 1' in page and '<p>За окном шёл снег.</p>' in page   # по умолчанию – первая глава
    second = client.get('/books/1/chapters/2').get_data(as_text=True)
    assert '<p>Утро второго дня.</p>' in second and 'За окном шёл снег' not in second
    assert 'aria-current="true"' in second and '3 слова в тексте' in second


def test_chapter_text_is_escaped(client, post):
    login(post)
    create_book(post, text='<script>alert(1)</script> привет\n<b>жирный</b>')
    page = client.get('/books/1/chapters').get_data(as_text=True)
    assert '<script>alert(1)' not in page and '&lt;script&gt;alert(1)&lt;/script&gt; привет' in page and '<b>жирный' not in page


def test_chapter_text_from_different_encodings_and_docx(client, post):
    """TXT из Блокнота («Юникод» = UTF-16, UTF-8 с меткой, Windows-1251) и DOCX читаются без «кракозябр»."""
    login(post)
    n = 0
    for encoding in ('utf-8', 'utf-8-sig', 'cp1251', 'utf-16', 'utf-16-be'):
        n += 1
        raw = TEXT.encode(encoding)
        if encoding == 'utf-16-be':
            raw = b'\xfe\xff' + raw                        # utf-16-be в Python пишется без метки, Блокнот её добавляет
        if n == 1:
            post('/books/new', book_data(text_file=(io.BytesIO(raw), f'{encoding}.txt')), **MULTIPART)
        else:
            post('/books/1/chapters/new', {'title': encoding, 'target_words': '', 'text_file': (io.BytesIO(raw), f'{encoding}.txt')}, **MULTIPART)
        page = client.get(f'/books/1/chapters/{n}').get_data(as_text=True)
        assert '<p>Анна проснулась рано.</p>' in page and '12 слов в тексте' in page, encoding
    post('/books/1/chapters/new', {'title': 'docx', 'target_words': '',
                                   'text_file': (io.BytesIO(docx_bytes(['Зима – моё любимое время года.', 'Анна проснулась рано.'])), 'глава.docx')},
         **MULTIPART)
    page = client.get(f'/books/1/chapters/{n + 1}').get_data(as_text=True)
    assert '<p>Анна проснулась рано.</p>' in page and 'из файла «глава.docx»' in page



def test_pdf_upload_extracts_text_and_counts_words(client, post):
    login(post)
    raw = pdf_bytes()
    response = post('/books/new', book_data(text_file=(io.BytesIO(raw), 'chapter.pdf')), **MULTIPART)
    assert response.status_code == 302
    page = client.get('/books/1/chapters').get_data(as_text=True)
    assert 'Anna entered the room.' in page
    assert 'из файла «chapter.pdf»' in page


def test_unknown_and_foreign_chapters_are_404(client, post):
    login(post)
    create_book(post)
    assert client.get('/books/1/chapters/99').status_code == 404
    assert client.get('/books/99/chapters').status_code == 404
    post('/logout')
    other = {'login': 'maria', 'password': 'secret1', 'password2': 'secret1'}
    post('/register', other)
    post('/login', other)
    assert client.get('/books/1/chapters').status_code == 404
    assert client.get('/books/1/chapters/1').status_code == 404


def test_chapters_page_requires_login(client):
    assert client.get('/books/1/chapters').headers['Location'].endswith('/login')


def test_edit_from_chapters_tab_returns_to_the_chapter(client, post):
    login(post)
    create_book(post, text=None)
    page = client.get('/books/1/chapters').get_data(as_text=True)
    assert '/books/1/chapters/1/edit?back=chapters' in page                        # «Редактировать» помнит, откуда пришли
    form = client.get('/books/1/chapters/1/edit?back=chapters').get_data(as_text=True)
    assert 'href="/books/1/chapters/1"' in form and 'class="is-active" aria-current="page">Главы' in form   # «Отмена» и вкладка
    r = post('/books/1/chapters/1/edit?back=chapters', {'title': 'Начало', 'target_words': '800',
                                                        'text_file': (io.BytesIO('Первая строка.'.encode()), 'a.txt')}, **MULTIPART)
    assert r.status_code == 302 and r.headers['Location'].endswith('/books/1/chapters/1')
    page = client.get(r.headers['Location']).get_data(as_text=True)
    assert 'Начало' in page and '<p>Первая строка.</p>' in page and 'Глава сохранена' in page


def test_edit_from_progress_tab_still_returns_to_progress(client, post):
    login(post)
    create_book(post, text=None)
    r = post('/books/1/chapters/1/edit', {'title': 'Начало', 'target_words': '800'})
    assert r.status_code == 302 and r.headers['Location'].endswith('/books/1/progress')
    assert 'href="/books/1/progress"' in client.get('/books/1/chapters/1/edit').get_data(as_text=True)


def test_new_chapter_from_chapters_tab_opens_it(client, post):
    login(post)
    create_book(post, text=None)
    r = post('/books/1/chapters/new?back=chapters', {'title': 'Вторая', 'target_words': '',
                                                     'text_file': (io.BytesIO('Текст второй.'.encode()), 'b.txt')}, **MULTIPART)
    assert r.status_code == 302 and r.headers['Location'].endswith('/books/1/chapters/2')
    assert '<p>Текст второй.</p>' in client.get(r.headers['Location']).get_data(as_text=True)


def test_navigation_links_to_chapters(client, post):
    login(post)
    create_book(post)
    assert 'href="/books/1/chapters"' in client.get('/books').get_data(as_text=True)               # кнопка в списке книг
    assert 'href="/books/1/chapters/1"' in client.get('/books/1/progress').get_data(as_text=True)  # название главы в «Прогрессе»
    assert '>Главы</a>' in client.get('/books/1/characters').get_data(as_text=True)                # вкладка


def test_chapter_list_does_not_load_texts(app, client, post):
    login(post)
    create_book(post)
    conn = db.connect(app.config['DB_PATH'])
    ch = db.list_chapters(conn, 1)[0]
    conn.close()
    assert 'text' not in ch and ch['has_text'] == 1 and ch['text_words'] == 12
