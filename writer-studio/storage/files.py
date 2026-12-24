import codecs
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from pdf_import import PDFImportError, extract_pdf

from .connection import FormError

TEXT_EXT = ('.txt', '.docx', '.pdf')

IMAGE_EXT = ('.png', '.jpg', '.jpeg')

WORD_RE = re.compile(r"\w+(?:[-'’]\w+)*")


# Слова – последовательности букв и цифр; «по-
# русски» и «кто-то» считаются одним словом.
def count_words(text):
    return len(WORD_RE.findall(text or ''))


# Текст из байтов TXT. Кодировку определяем по началу файла: UTF-16 (в Блокноте Windows
# это «Юникод») – по метке BOM, затем UTF-8 (с меткой или без), иначе Windows-1251.
def _decode_txt(raw):
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return raw.decode('utf-16')  # метка BOM сама подсказывает порядок байтов и убирается
        except UnicodeDecodeError:
            pass
    for encoding in ('utf-8-sig', 'cp1251'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FormError('Не удалось прочитать файл: неизвестная кодировка', 'text_file')


# Извлекает текст из TXT, DOCX или PDF с текстовым слоем.
# Нормализует переносы строк и сообщает причину отказа для формы импорта.
def read_text_file(path):
    path = Path(path)
    extension = path.suffix.lower()
    if extension == '.txt':
        text = _decode_txt(path.read_bytes())
        return text.replace('\r\n', '\n').replace('\r', '\n')
    if extension == '.pdf':
        try:
            return extract_pdf(path)
        except PDFImportError as error:
            raise FormError(str(error), 'text_file') from error
    if extension == '.docx':
        word_namespace = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        try:
            with zipfile.ZipFile(path) as archive:
                root = ElementTree.fromstring(archive.read('word/document.xml'))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise FormError('Не удалось прочитать файл DOCX', 'text_file') from None
        return '\n'.join(
            ''.join(text_node.text or '' for text_node in paragraph.iter(word_namespace + 't'))
            for paragraph in root.iter(word_namespace + 'p')
        )
    raise FormError('Можно загрузить только файл TXT, DOCX или PDF', 'text_file')


# Читает файл и готовит имя
# источника и число слов для
# базы.
def _chapter_text_values(path, display_name=None):
    text = read_text_file(path)
    return text, display_name or Path(path).name, count_words(text)


def read_chapter_document(path, display_name=None):
    """Готовит одну и ту же разметку для выбора файла и обычной отправки формы."""
    from manuscript import clean_document, paragraphs
    from pdf_layout import import_pdf_layout
    from word_document import import_docx

    source = Path(path)
    try:
        if source.suffix.lower() == '.pdf':
            markup = import_pdf_layout(source)
        elif source.suffix.lower() == '.docx':
            markup = import_docx(source)
        else:
            markup = paragraphs(read_text_file(source))
    except PDFImportError as error:
        raise FormError(str(error), 'text_file') from error
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError, ValueError) as error:
        raise FormError('Не удалось прочитать файл DOCX.', 'text_file') from error
    markup, plain_text = clean_document(markup)
    return markup, plain_text, display_name or source.name
