"""Исходные страницы и текст главы сохраняются независимо."""
from io import BytesIO

from test_chapters import MULTIPART, create_book, login, pdf_bytes


def test_original_from_editor_is_unchanged_and_private(client, post):
    login(post)
    create_book(post, text=None)
    original = pdf_bytes()
    preview = post('/books/1/chapters/import', {'text_file': (BytesIO(original), 'Глава.pdf')}, **MULTIPART)
    assert preview.status_code == 200
    path = '/books/1/chapters/1'
    response = post(path + '/edit?back=chapters', {
        'title': 'Глава',
        'manuscript': preview.json['markup'],
        'source_name': preview.json['filename'],
        'original_pdf': (BytesIO(original), 'Глава.pdf'),
        'replace_source': '1',
    }, **MULTIPART)
    assert response.status_code == 302
    page = client.get(path).get_data(as_text=True)
    assert '<iframe' in page and 'Anna entered the room.' in page and '4 слова в тексте' in page
    pdf_url = path + '/original-pdf'
    result = client.get(pdf_url)
    assert result.mimetype == 'application/pdf' and result.data == original
    assert result.headers['Cache-Control'] == 'private, no-store'
    assert client.get(pdf_url, headers={'Range': 'bytes=0-7'}).status_code == 206
    assert post(path + '/edit', {'title': 'Глава', 'manuscript': '<p>Новый текст</p>'}).status_code == 302
    assert client.get(pdf_url).data == original
    assert '2 слова в тексте' in client.get(path).get_data(as_text=True)
    post('/logout')
    credentials = {'login': 'another_author', 'password': 'sample-test-pass', 'password2': 'sample-test-pass'}
    post('/register', credentials)
    post('/login', credentials)
    assert client.get(pdf_url).status_code == 404


def test_first_chapter_keeps_pdf_and_new_text_source_replaces_it(client, post):
    login(post)
    data = pdf_bytes()
    from test_chapters import book_data
    assert post('/books/new', book_data(text_file=(BytesIO(data), 'Глава.pdf')), **MULTIPART).status_code == 302
    path = '/books/1/chapters/1'
    assert client.get(path + '/original-pdf').data == data
    assert post(path + '/edit', {'title': 'Глава', 'replace_source': '1',
                               'source_name': 'text.txt', 'manuscript': '<p>Другой текст</p>'}).status_code == 302
    assert client.get(path + '/original-pdf').status_code == 404


def test_word_can_keep_an_automatic_preview_or_exact_pdf_copy(client, post, monkeypatch):
    from test_chapters import docx_bytes

    login(post)
    create_book(post, text=None)
    source = docx_bytes(['Word chapter'])
    rendered = pdf_bytes()
    monkeypatch.setattr('routes_chapters.render_docx_preview', lambda path: rendered)
    path = '/books/1/chapters/1'
    assert post(path + '/edit', {
        'title': 'Глава Word', 'manuscript': '<p>Word chapter</p>', 'source_name': 'Глава.docx',
        'original_docx': (BytesIO(source), 'Глава.docx'), 'replace_source': '1',
    }, **MULTIPART).status_code == 302
    assert client.get(path + '/original-pdf').data == rendered
    assert 'Word chapter' in client.get(path).get_data(as_text=True)

    other = rendered.replace(b'Anna entered', b'John entered')
    assert post(path + '/edit', {'title': 'Глава Word',
                               'original_pdf': (BytesIO(other), 'Из Word.pdf')}, **MULTIPART).status_code == 302
    assert client.get(path + '/original-pdf').data == other
