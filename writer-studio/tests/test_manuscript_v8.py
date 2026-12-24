"""Проверки хранения документа, обмена с Word и предыдущей версии базы."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import db
from manuscript import clean_document, paragraphs
from word_document import export_docx, import_docx


class ManuscriptTests(unittest.TestCase):
    # Создаёт отдельную книгу с первой главой для каждого сценария.
    # Использует временную папку, поэтому не касается данных автора.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'студия.db'
        self.connection = db.connect(self.path)
        self.addCleanup(self.connection.close)
        author = db.register_user(self.connection, 'author', 'secret1', 'secret1')
        self.book = db.create_book(self.connection, author, 'Роман', '', 50, date.today()+timedelta(days=30))
        self.chapter = db.list_chapters(self.connection, self.book)[0]['id']

    # Сохраняет смешанное оформление и перечитывает данные новым подключением.
    # Проверяет синхронное обновление числа слов и защиту от устаревшей правки.
    def test_reopen_and_conflict(self):
        markup, plain = clean_document('<p>Зима <b>пришла</b>.</p>')
        old = db.chapter_revision(db.get_chapter(self.connection, self.book, self.chapter))
        db.save_chapter(self.connection, self.book, 'Зима', 10, self.chapter,
                        document=(markup, plain, 'План.txt'), expected_revision=old)
        connection = db.connect(self.path)
        self.addCleanup(connection.close)
        saved = db.get_chapter(connection, self.book, self.chapter)
        self.assertEqual((saved['text'], saved['text_words'], saved['markup']), ('Зима пришла.', 2, markup))
        self.assertEqual(db.list_chapters(connection, self.book)[0]['words'], 2)
        with self.assertRaises(db.FormError):
            db.save_chapter(connection, self.book, 'Осень', 40, self.chapter, expected_revision=old)
        self.assertEqual(db.get_chapter(connection, self.book, self.chapter)['title'], 'Зима')

    # Заменяет оформленный текст обычным файлом через прежний интерфейс.
    # Подтверждает, что страница чтения больше не получит устаревшую разметку.
    def test_replace_file_and_clear(self):
        doc = (*clean_document('<p><i>Осень</i></p>'), 'осень.txt')
        db.save_chapter(self.connection, self.book, 'Глава', 20, self.chapter, document=doc)
        text_file = Path(self.folder.name) / 'Зима.txt'
        text_file.write_bytes('Начался снег.'.encode('cp1251'))
        db.load_chapter_text(self.connection, self.chapter, text_file)
        saved = db.get_chapter(self.connection, self.book, self.chapter)
        self.assertIsNone(saved['markup'])
        self.assertEqual(saved['text'], 'Начался снег.')
        db.save_chapter(self.connection, self.book, 'Глава', 20, self.chapter, document=('', '', saved['text_file']))
        self.assertEqual(db.chapter_words(self.connection, self.chapter), 0)

    # Открывает прежнюю базу без таблицы форматирования.
    # Проверяет, что при обновлении загруженный раньше текст остаётся на месте.
    def test_existing_database(self):
        self.connection.execute('DROP TRIGGER reset_chapter_format')
        self.connection.execute('DROP TABLE chapter_documents')
        with self.connection:
            self.connection.execute("UPDATE chapters SET text='Ранняя версия', text_words=2 WHERE id=?", (self.chapter,))
        upgraded = db.connect(self.path)
        self.addCleanup(upgraded.close)
        self.assertEqual(db.get_chapter(upgraded, self.book, self.chapter)['text'], 'Ранняя версия')

    # Экспортирует выделение и выравнивание в DOCX и импортирует его обратно.
    # Проверяет русский текст, литералы HTML и фильтрацию посторонней разметки.
    def test_word_round_trip(self):
        source = '<p align="right"><b>Глава</b> <i>первая</i> &amp; мир</p>'
        file = Path(self.folder.name) / 'Глава.docx'
        file.write_bytes(export_docx(source).read())
        self.assertEqual(import_docx(file), source)
        self.assertEqual(db.read_text_file(file), 'Глава первая & мир')
        self.assertEqual(paragraphs('А < Б'), '<p>А &lt; Б</p>')
        self.assertEqual(clean_document('<p onclick="x()">Текст<img src="x"></p>')[0], '<p>Текст</p>')


def test_saved_markup_retains_normal_editor_styles_but_not_arbitrary_css():
    html = ('<p style="text-indent:18pt;margin-bottom:9pt;text-align:center">'
            '<span style="font-size:16px;color:rgb(20, 30, 40);background-image:url(https://example.test/x);position:fixed">Текст</span></p>')
    markup, words = clean_document(html)
    assert words == 'Текст'
    assert 'align="center"' in markup
    assert 'text-indent:18pt;margin-bottom:9pt' in markup
    assert 'font-size:16px;color:rgb(20, 30, 40)' in markup
    assert 'url' not in markup and 'position' not in markup
    assert clean_document(markup)[0] == markup


def test_word_direct_paragraph_indents_and_spacing_survive_save(tmp_path):
    from zipfile import ZipFile
    original = tmp_path / 'Отступы.docx'
    with ZipFile(original, 'w') as archive:
        archive.writestr('word/document.xml', '''
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:pPr><w:pStyle w:val="Heading2"/><w:ind w:firstLine="360"/>
                    <w:spacing w:after="240"/></w:pPr><w:r><w:t>Заголовок</w:t></w:r>
              </w:p></w:body>
            </w:document>''')
    markup = import_docx(original)
    assert markup == '<h2 style="text-indent:18pt;margin-bottom:12pt">Заголовок</h2>'
    assert clean_document(markup) == (markup, 'Заголовок')
