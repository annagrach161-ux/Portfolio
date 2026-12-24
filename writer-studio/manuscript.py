"""Разрешённые элементы рукописи и представление текста для SQLite."""

import re
from html import escape
from html.parser import HTMLParser

BLOCKS = {'p', 'div', 'h1', 'h2', 'h3', 'blockquote', 'li', 'ol', 'ul'}
INLINE = {'b', 'strong', 'i', 'em', 'u', 's', 'strike', 'sup', 'sub', 'font', 'span'}
FONTS = {'Arial', 'Georgia', 'Verdana', 'Times New Roman', 'Courier New'}


# В редакторе браузер иногда записывает оформление как CSS, а не тегами.
# Разрешаем только конкретные безопасные значения; URL и произвольные CSS не проходят.
LENGTH = re.compile(r'-?(?:[0-9]{1,3}(?:\.[0-9]{1,4})?|\.[0-9]{1,4})(?:pt|px|em|rem)')
COLOR = re.compile(r'#[0-9a-fA-F]{6}|rgb\(\s*\d{1,3},\s*\d{1,3},\s*\d{1,3}\s*\)')
BLOCK_LENGTHS = {'text-indent', 'margin-left', 'margin-right', 'margin-top', 'margin-bottom'}


def safe_styles(tag, style):
    properties = {}
    for declaration in style.split(';'):
        key, _, value = declaration.partition(':')
        key, value = key.strip().lower(), value.strip()
        if key in {'color', 'background-color'} and COLOR.fullmatch(value):
            properties[key] = value
        elif key == 'font-family' and value.strip("'\"") in FONTS:
            properties[key] = value.strip("'\"")
        elif key == 'font-size' and LENGTH.fullmatch(value) and not value.startswith('-'):
            properties[key] = value
        elif key == 'font-style' and value in {'normal', 'italic', 'oblique'}:
            properties[key] = value
        elif key == 'font-weight' and value in {'normal', 'bold', '400', '500', '600', '700', '800', '900'}:
            properties[key] = value
        elif key in {'text-decoration', 'text-decoration-line'} and value in {
            'none', 'underline', 'line-through', 'underline line-through', 'line-through underline'
        }:
            properties[key] = value
        elif tag in BLOCKS and key in BLOCK_LENGTHS and (value == '0' or LENGTH.fullmatch(value)):
            properties[key] = value
        elif tag in BLOCKS and key == 'line-height' and (
            LENGTH.fullmatch(value) and not value.startswith('-')
            or re.fullmatch(r'[1-3](?:\.[0-9]{1,3})?', value)
        ):
            properties[key] = value
    return ';'.join(f'{key}:{value}' for key, value in properties.items())


# Переносит строки загруженного файла в отдельные абзацы.
# Экранирует текст до вставки, в том числе похожие на HTML фрагменты.
def paragraphs(text):
    return ''.join('<p>' + escape(line) + '</p>' for line in (text or '').split('\n'))


class ManuscriptParser(HTMLParser):
    # Собирает разметку, открытые теги и текст независимо.
    # Текстовое представление используется для статистики книги.
    def __init__(self):
        super().__init__()
        self.markup = []
        self.words = []
        self.open_tags = []

    # Сохраняет только оформление, поддерживаемое панелью редактора.
    # Имена тегов и значения атрибутов проходят проверку до записи.
    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == 'br':
            self.markup.append('<br>')
            self.words.append('\n')
            return
        if tag not in BLOCKS | INLINE:
            return
        allowed = {}
        alignment = attributes.get('align') or ''
        style = attributes.get('style') or ''
        match = re.search(r'(?:^|;)\s*text-align:\s*(left|right|center|justify)\s*(?:;|$)', style)
        if tag in BLOCKS:
            self.words.append('\n')
            if match or alignment in {'left', 'right', 'center', 'justify'}:
                allowed['align'] = match.group(1) if match else alignment
        if tag == 'font':
            for name, value in attrs:
                if (
                    name == 'face'
                    and value in FONTS
                    or name == 'size'
                    and value in tuple('1234567')
                    or name == 'color'
                    and re.fullmatch(r'#[0-9a-fA-F]{6}', value or '')
                ):
                    allowed[name] = value
        style = safe_styles(tag, style)
        if style:
            allowed['style'] = style
        serialized = ''.join(f' {name}="{escape(value, quote=True)}"' for name, value in allowed.items())
        self.markup.append(f'<{tag}{serialized}>')
        self.open_tags.append(tag)

    # Закрывает оформленные фрагменты в порядке вложенности.
    # Отделяет абзацы, чтобы соседние слова не склеивались при подсчёте.
    def handle_endtag(self, tag):
        if tag in self.open_tags:
            while self.open_tags:
                opened = self.open_tags.pop()
                self.markup.append(f'</{opened}>')
                if opened == tag:
                    break
            if tag in BLOCKS:
                self.words.append('\n')

    # Добавляет текстовый фрагмент в обе версии документа.
    # Специальные символы остаются видимыми в браузере как обычный текст.
    def handle_data(self, data):
        data = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", data)
        self.markup.append(escape(data))
        self.words.append(data)


# Возвращает безопасный HTML и текст из одного документа.
# Завершает незакрытые теги после обработки вставки из буфера обмена.
def clean_document(markup):
    parser = ManuscriptParser()
    parser.feed(markup)
    parser.close()
    while parser.open_tags:
        parser.handle_endtag(parser.open_tags[-1])
    return ''.join(parser.markup), ''.join(parser.words).strip()
