"""Преобразование форматирования главы в документ Microsoft Word."""

from html import escape
from io import BytesIO
from xml.etree import ElementTree as XML
from zipfile import ZIP_DEFLATED, ZipFile

from manuscript import BLOCKS, clean_document

WORD_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
PACKAGE_NS = 'http://schemas.openxmlformats.org/package/2006'


# Создаёт элемент WordprocessingML в пространстве имён Word.
# Одноимённые атрибуты также получают нужный префикс.
def word_element(parent, name, **attributes):
    return XML.SubElement(
        parent,
        f'{{{WORD_NS}}}{name}',
        {f'{{{WORD_NS}}}{key}': str(value) for key, value in attributes.items()},
    )


# Записывает текст с текущим набором свойств шрифта.
# Сохраняет начальные и конечные пробелы внутри выделенного фрагмента.
def append_run(paragraph, text, styles):
    run = word_element(paragraph, 'r')
    properties = word_element(run, 'rPr')
    for property_name, attributes in styles.items():
        word_element(properties, property_name, **attributes)
    content = word_element(run, 't')
    content.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    content.text = text


# Обходит абзацы, списки и вложенное оформление в порядке чтения.
# Вложенные фрагменты наследуют шрифт, начертание и размер родителя.
def write_content(body, node, paragraph=None, styles=None, list_prefix=''):
    styles = dict(styles or {})
    tag = node.tag
    if tag in BLOCKS - {'ol', 'ul'}:
        paragraph = word_element(body, 'p')
        properties = word_element(paragraph, 'pPr')
        if node.get('align'):
            word_element(
                properties, 'jc', val={'justify': 'both'}.get(node.get('align'), node.get('align'))
            )
        if tag in {'h1', 'h2', 'h3'}:
            styles.update(b={}, sz={'val': {'h1': 40, 'h2': 32, 'h3': 28}[tag]})
        if list_prefix:
            append_run(paragraph, list_prefix, styles)
    if tag in {'b', 'strong', 'i', 'em', 'u', 's', 'strike', 'sup', 'sub'}:
        word_property = {
            'strong': 'b',
            'em': 'i',
            's': 'strike',
            'sup': 'vertAlign',
            'sub': 'vertAlign',
        }.get(tag, tag)
        styles[word_property] = (
            {'val': 'single'}
            if tag == 'u'
            else {'val': {'sup': 'superscript', 'sub': 'subscript'}[tag]}
            if tag in {'sup', 'sub'}
            else {}
        )
    if tag == 'font':
        if node.get('size'):
            styles['sz'] = {'val': [16, 20, 24, 28, 36, 48, 72][int(node.get('size')) - 1]}
        if node.get('face'):
            styles['rFonts'] = {'ascii': node.get('face'), 'hAnsi': node.get('face')}
        if node.get('color'):
            styles['color'] = {'val': node.get('color')[1:]}
    if tag == 'br':
        if paragraph is None:
            paragraph = word_element(body, 'p')
        word_element(word_element(paragraph, 'r'), 'br')
    if node.text:
        if paragraph is None:
            paragraph = word_element(body, 'p')
        append_run(paragraph, node.text, styles)
    for index, child in enumerate(node, 1):
        prefix = f'{index}. ' if tag == 'ol' else '• ' if tag == 'ul' else ''
        if paragraph is None and child.tag not in BLOCKS:
            paragraph = word_element(body, 'p')
        write_content(body, child, paragraph, styles, prefix)
        if child.tag in BLOCKS and tag not in BLOCKS - {'ol', 'ul'}:
            paragraph = None
        if child.tail:
            if paragraph is None:
                paragraph = word_element(body, 'p')
            append_run(paragraph, child.tail, styles)


# Формирует самостоятельный DOCX с текстом и оформлением.
# Возвращает архив в памяти для скачивания без временных файлов.
def export_docx(markup):
    safe_html, _ = clean_document(markup)
    tree = XML.fromstring('<article>' + safe_html.replace('<br>', '<br/>') + '</article>')
    document = XML.Element(f'{{{WORD_NS}}}document')
    write_content(word_element(document, 'body'), tree)
    stream = BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        archive.writestr(
            '[Content_Types].xml',
            f'<Types xmlns="{PACKAGE_NS}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        )
        archive.writestr(
            '_rels/.rels',
            f'<Relationships xmlns="{PACKAGE_NS}/relationships"><Relationship Id="document" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        )
        archive.writestr(
            'word/document.xml', XML.tostring(document, encoding='utf-8', xml_declaration=True)
        )
    stream.seek(0)
    return stream


# Извлекает абзацы и прямое оформление текста из основной части DOCX.
# Ссылки и таблицы читаются в порядке документа как последовательность абзацев.
def import_docx(path):
    with ZipFile(path) as archive:
        document = XML.fromstring(archive.read('word/document.xml'))
    namespace = {'w': WORD_NS}
    output = []
    for paragraph in document.findall('.//w:p', namespace):
        alignment = paragraph.find('w:pPr/w:jc', namespace)
        alignment = alignment.get(f'{{{WORD_NS}}}val', '') if alignment is not None else ''
        alignment = 'justify' if alignment == 'both' else alignment
        attributes = f' align="{alignment}"' if alignment in {'left', 'right', 'center', 'justify'} else ''
        style_name = paragraph.find('w:pPr/w:pStyle', namespace)
        style_name = style_name.get(f'{{{WORD_NS}}}val', '') if style_name is not None else ''
        tag = {'Heading1': 'h1', 'Heading2': 'h2', 'Heading3': 'h3'}.get(style_name, 'p')
        spacing = []
        for element, name, css_property, sign in (
            ('ind', 'firstLine', 'text-indent', 1),
            ('ind', 'hanging', 'text-indent', -1),
            ('ind', 'left', 'margin-left', 1),
            ('ind', 'right', 'margin-right', 1),
            ('spacing', 'before', 'margin-top', 1),
            ('spacing', 'after', 'margin-bottom', 1),
        ):
            setting = paragraph.find(f'w:pPr/w:{element}', namespace)
            if setting is not None:
                raw = setting.get(f'{{{WORD_NS}}}{name}', '')
                try:
                    points = int(raw) * sign / 20
                except (ValueError, OverflowError):
                    continue
                if -144 <= points <= 144:
                    spacing.append(f'{css_property}:{points:g}pt')
        if spacing:
            attributes += f' style="{";".join(spacing)}"'
        markup = [f'<{tag}{attributes}>']
        for run in paragraph.findall('.//w:r', namespace):
            fragment = ''.join(
                escape(element.text or '')
                if element.tag == f'{{{WORD_NS}}}t'
                else '<br>'
                if element.tag in {f'{{{WORD_NS}}}br', f'{{{WORD_NS}}}cr'}
                else '    '
                for element in run
                if element.tag in {f'{{{WORD_NS}}}{key}' for key in ('t', 'br', 'cr', 'tab')}
            )
            for word_tag, html_tag in (('b', 'b'), ('i', 'i'), ('u', 'u'), ('strike', 's')):
                setting = run.find(f'w:rPr/w:{word_tag}', namespace)
                if setting is not None and setting.get(f'{{{WORD_NS}}}val') not in (
                    '0',
                    'false',
                    'off',
                    'none',
                ):
                    fragment = f'<{html_tag}>{fragment}</{html_tag}>'
            for word_property, attr, html_attr in [
                ('rFonts', 'ascii', 'face'),
                ('color', 'val', 'color'),
                ('sz', 'val', 'size'),
            ]:
                setting = run.find(f'w:rPr/w:{word_property}', namespace)
                if setting is not None:
                    value = setting.get(f'{{{WORD_NS}}}{attr}', '')
                    if word_property == 'sz':
                        if not value.isdecimal() or len(value) > 4:
                            continue
                        sizes = (16, 20, 24, 28, 36, 48, 72)
                        value = str(
                            1 + min(range(len(sizes)), key=lambda index: abs(sizes[index] - int(value)))
                        )
                    if word_property == 'color':
                        value = '#' + value
                    fragment = f'<font {html_attr}="{escape(value, quote=True)}">{fragment}</font>'
            markup.append(fragment)
        output.append(''.join(markup) + f'</{tag}>')
    return clean_document(''.join(output))[0]


# Регистрирует стандартный префикс Word для сериализации DOCX.
XML.register_namespace('w', WORD_NS)
