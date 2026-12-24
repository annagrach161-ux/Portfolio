"""Проверки импорта PDF, в котором настоящие абзацы разбиты по ширине листа."""

from io import BytesIO

import pymupdf

from test_chapters import MULTIPART, create_book, login


def _sample_pdf():
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        for x, word in ((235, 'Angel'), (289, '-'), (302, 'Guardian')):
            page.insert_text((x, 65), word, fontsize=18)
        page.insert_text((80, 110), 'Winter was her favourite time of year.')
        page.insert_text((50, 125), 'She watched the snow.', fontname='heit')
        page.insert_text((80, 140), 'The school was quiet.')
        page.insert_text((50, 155), 'Nobody had come to class yet.')
        page.insert_text((50, 184), '- Where is everyone?')
        page.insert_text((295, 773), '1')
        return pdf.tobytes()


def test_pdf_preview_and_direct_save_use_same_paragraphs(client, post):
    login(post)
    create_book(post)
    data = _sample_pdf()
    preview = post('/books/1/chapters/import', {
        'text_file': (BytesIO(data), 'Chapter.pdf'),
    }, **MULTIPART)
    assert preview.status_code == 200
    markup = preview.json['markup']
    assert '<h2 align="center">Angel - Guardian</h2>' in markup
    assert markup.count('<p') == 3
    assert 'year. <em>She watched the snow.</em></p>' in markup
    assert 'quiet. Nobody had come to class yet.</p>' in markup
    assert '<p>1</p>' not in markup
    path = '/books/1/chapters/1'
    result = post(path + '/edit?back=chapters', {
        'title': 'Chapter one', 'text_file': (BytesIO(data), 'Chapter.pdf'),
    }, **MULTIPART)
    assert result.status_code == 302
    assert markup in client.get(path).get_data(as_text=True)
    assert markup in client.get(path + '/edit?back=chapters').get_data(as_text=True)
    assert client.get(path + '/original-pdf').data == data
