"""Извлечение текста из PDF с запасным способом чтения и понятными ошибками."""

import logging
import sys
from pathlib import Path

VENDOR_DIRECTORY = Path(__file__).resolve().parent / "vendor"


class PDFImportError(ValueError):
    """Ошибка чтения PDF, которую можно показать автору."""


# Извлекает текстовый слой PDF с помощью доступных
# библиотек. Сообщает о сканах, повреждённых и защищённых
# файлах.
def extract_pdf(pdf_path):
    pdf_path = Path(pdf_path)
    with pdf_path.open('rb') as stream:
        if b'%PDF-' not in stream.read(1024):
            raise PDFImportError('Файл не является корректным PDF.')
    # Сначала используем вложенную копию pypdf; при ошибке пробуем PyMuPDF.
    # Зависимости загружаются здесь, чтобы можно было продолжить со вторым движком.
    if VENDOR_DIRECTORY.is_dir() and str(VENDOR_DIRECTORY) not in sys.path:
        sys.path.insert(0, str(VENDOR_DIRECTORY))
    reader_errors = []
    text_layer_missing = False
    try:
        from pypdf import PdfReader

        with pdf_path.open('rb') as stream:
            reader = PdfReader(stream, strict=False)
            if reader.is_encrypted and not reader.decrypt(''):
                raise PDFImportError('PDF защищён паролем. Снимите защиту перед загрузкой.')
            extracted_text = '\n'.join(page.extract_text() or '' for page in reader.pages)
        if extracted_text.strip():
            return extracted_text.replace('\r\n', '\n').replace('\r', '\n')
        text_layer_missing = True
    except PDFImportError:
        raise
    except Exception as error:
        reader_errors.append(error)
        logging.exception('pypdf extraction failed')
    try:
        import pymupdf

        with pymupdf.open(str(pdf_path)) as document:
            if document.needs_pass and not document.authenticate(''):
                raise PDFImportError('PDF защищён паролем. Снимите защиту перед загрузкой.')
            extracted_text = '\n'.join(page.get_text(sort=True) for page in document)
        if extracted_text.strip():
            return extracted_text.replace('\r\n', '\n').replace('\r', '\n')
        text_layer_missing = True
    except PDFImportError:
        raise
    except Exception as error:
        reader_errors.append(error)
        logging.exception('PyMuPDF extraction failed')
    if text_layer_missing:
        raise PDFImportError(
            'В PDF нет извлекаемого текста. Для скана сначала выполните OCR или загрузите TXT/DOCX.'
        )
    if reader_errors and all(isinstance(error, ImportError) for error in reader_errors):
        raise PDFImportError(
            'Не установлены библиотеки PDF. Запустите «Запустить сайт.bat» для установки зависимостей.'
        )
    raise PDFImportError('Не удалось разобрать PDF. Проверьте, что файл открывается и не повреждён.')
