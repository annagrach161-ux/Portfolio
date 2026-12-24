"""Восстанавливает редактируемые абзацы из координат текстового слоя PDF."""

import re
from collections import Counter
from dataclasses import dataclass
from html import escape
from statistics import median

from pdf_import import PDFImportError

DIALOGUE_START = re.compile(r'^[-–—]\s')
PAGE_LABEL = re.compile(r'\d{1,4}')


@dataclass
class PrintedLine:
    left: float
    right: float
    baseline: float
    size: float
    text: str
    markup: str


def _styled_span(span):
    """Переносит базовое выделение, а не позиционирование букв на странице."""
    text = escape(re.sub(r'\s+', ' ', span['text']))
    flags = span['flags']
    if flags & 2:
        text = f'<em>{text}</em>'
    if flags & 16:
        text = f'<strong>{text}</strong>'
    return text


def _printed_lines(page):
    """Фрагменты одной строки (например, части заголовка) имеют общую базовую линию."""
    rows = []
    for block in page.get_text('dict', flags=2).get('blocks', ()):
        for line in block.get('lines', ()):
            if line['dir'][0] < .95:
                continue
            spans = [span for span in line['spans'] if span['text'].strip()]
            if spans:
                rows.append(spans)
    rows.sort(key=lambda spans: (spans[0]['origin'][1], spans[0]['bbox'][0]))

    groups = []
    for spans in rows:
        first_span = spans[0]
        if (groups and abs(first_span['origin'][1] - groups[-1][0]['origin'][1]) <= 1.8
                and first_span['bbox'][0] - max(span['bbox'][2] for span in groups[-1]) <= 2.8 * first_span['size']):
            groups[-1].extend(spans)
        else:
            groups.append(spans.copy())

    printed_lines = []
    for spans in groups:
        spans.sort(key=lambda span: span['bbox'][0])
        plain_parts, markup_parts = [], []
        previous_span = None
        for span in spans:
            if previous_span:
                has_space = previous_span['text'][-1].isspace() or span['text'][0].isspace()
                gap = span['bbox'][0] - previous_span['bbox'][2]
                if not has_space and gap > .16 * span['size']:
                    plain_parts.append(' ')
                    markup_parts.append(' ')
            plain_parts.append(span['text'])
            markup_parts.append(_styled_span(span))
            previous_span = span
        printed_lines.append(PrintedLine(
            spans[0]['bbox'][0], max(span['bbox'][2] for span in spans),
            spans[0]['origin'][1], median(span['size'] for span in spans),
            re.sub(r'\s+', ' ', ''.join(plain_parts)).strip(), ''.join(markup_parts).strip(),
        ))
    return printed_lines


def _is_page_label(line, page):
    """Не переносит одиночный номер из нижнего или верхнего колонтитула в рукопись."""
    return PAGE_LABEL.fullmatch(line.text) and (
        line.baseline >= page.rect.height * .92 or line.baseline <= page.rect.height * .055
    )


def _page_metrics(lines, page_width, body_size):
    body_lines = [line for line in lines if line.size < body_size * 1.17]
    if not body_lines:
        return 0, page_width, body_size * 1.3, body_size
    left = Counter(round(line.left) for line in body_lines).most_common(1)[0][0]
    right = sorted(line.right for line in body_lines)[int((len(body_lines) - 1) * .85)]
    steps = [later.baseline - earlier.baseline for earlier, later in zip(body_lines, body_lines[1:])
             if .75 * body_size <= later.baseline - earlier.baseline <= 1.6 * body_size]
    return left, right, median(steps) if steps else body_size * 1.3, body_size


def _join_fragments(previous_line, line):
    """Мягкий перенос строки не должен разрывать слово или абзац."""
    if previous_line.text.endswith('\u00ad'):
        return '', line.markup
    if (re.search(r'[\w]-$', previous_line.text) and line.text[:1].islower()):
        return '', line.markup
    return ' ', line.markup


def _document_html(pages, body_size):
    output = []
    paragraph = []
    closing_tag = ''
    previous = None
    previous_right = None

    for page_number, (lines, page_width) in enumerate(pages):
        left, right, row_step, size = _page_metrics(lines, page_width, body_size)
        for line_index, line in enumerate(lines):
            is_heading = line.size >= body_size * 1.25
            indent = line.left - left
            same_page = previous is not None and line_index > 0
            continuation = previous is not None and closing_tag == '</p>' and not is_heading
            if continuation:
                if same_page:
                    baseline_gap = line.baseline - previous.baseline
                    continuation = (
                        0 < baseline_gap <= row_step * 1.29
                        and indent <= size * .85
                        and not DIALOGUE_START.match(line.text)
                    )
                else:
                    # Склеиваем оборванное предложение на границе листов,
                    # но не следующий абзац или новую реплику.
                    continuation = (
                        page_number > 0 and indent <= size * .85
                        and previous.right >= previous_right - size * 2.0
                        and not DIALOGUE_START.match(line.text)
                        and (
                            line.text[:1].islower()
                            or previous.text[-1:] not in '.!?…»'
                        )
                    )
            if continuation:
                separator, fragment = _join_fragments(previous, line)
                paragraph.extend((separator, fragment))
            else:
                if paragraph:
                    output.append(''.join(paragraph) + closing_tag)
                if is_heading:
                    center = abs((line.left + line.right) / 2 - page_width / 2) <= page_width * .10
                    alignment = 'center' if center else 'left'
                    paragraph = [f'<h2 align="{alignment}">', line.markup]
                    closing_tag = '</h2>'
                else:
                    attrs = ''
                    if indent > size * .85 and indent <= size * 4:
                        attrs = f' style="text-indent:{indent:.1f}pt"'
                    paragraph = [f'<p{attrs}>', line.markup]
                    closing_tag = '</p>'
            previous = line
            previous_right = right
    if paragraph:
        output.append(''.join(paragraph) + closing_tag)
    return ''.join(output).replace('\u00ad', '')


def import_pdf_layout(path):
    """Формат статей и рукописей восстанавливается приближённо; PDF хранится отдельно."""
    import pymupdf

    with open(path, 'rb') as stream:
        if b'%PDF-' not in stream.read(1024):
            raise PDFImportError('Файл не является корректным PDF.')
    try:
        with pymupdf.open(path) as document:
            if not document.is_pdf or not len(document):
                raise PDFImportError('Файл не является корректным PDF.')
            if document.needs_pass and not document.authenticate(''):
                raise PDFImportError('PDF защищён паролем. Снимите защиту перед загрузкой.')
            pages = [
                ([line for line in _printed_lines(page) if not _is_page_label(line, page)], page.rect.width)
                for page in document
            ]
    except (RuntimeError, ValueError, OSError) as error:
        if isinstance(error, PDFImportError):
            raise
        raise PDFImportError('Не удалось разобрать PDF. Проверьте, что файл открывается и не повреждён.') from error
    sizes = [line.size for lines, _ in pages for line in lines]
    if not sizes:
        raise PDFImportError(
            'В PDF нет извлекаемого текста. Для скана сначала выполните OCR или загрузите TXT/DOCX.'
        )
    return _document_html(pages, median(sizes))
