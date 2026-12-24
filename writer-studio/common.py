"""Общие помощники для страниц: подключение к базе, защита страниц, загрузка файлов."""

import contextlib
import functools
import os
import tempfile
import uuid
from pathlib import Path

from flask import abort, current_app, g, redirect, url_for

import db

IMAGE_SIGNATURES = (b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')  # начало файлов PNG и JPEG


# Одно подключение к базе на запрос;
# закрывается автоматически (см. app.py).
def get_database_connection():
    if 'database_connection' not in g:
        g.database_connection = db.connect(current_app.config['DB_PATH'])
    return g.database_connection


# Страница только для вошедших: гостя
# перенаправляет на страницу входа.
def login_required(view):
    # Проверяет наличие активного пользователя
    # перед вызовом защищённой страницы.
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for('login'))
        return view(*args, **kwargs)

    return wrapped


# Книга текущего пользователя; чужая или
# несуществующая книга – ошибка 404.
def book_or_404(book_id):
    book = db.get_book(get_database_connection(), g.user['id'], book_id)
    if book is None:
        abort(404)
    return book


# Сохраняет загруженную картинку (PNG или JPG) в uploads под случайным
# именем. Возвращает имя файла для базы или None, если файл не выбран.
def save_image(file, field):
    if file is None or not file.filename:
        return None
    extension = Path(file.filename).suffix.lower()
    head = file.stream.read(8)
    file.stream.seek(0)
    if extension not in db.IMAGE_EXT or not head.startswith(IMAGE_SIGNATURES):
        raise db.FormError('Можно загрузить только изображение PNG или JPG', field)
    uploads = Path(current_app.config['UPLOADS'])
    uploads.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + extension
    file.save(uploads / name)
    return name


# Удаляет файл из uploads (если он там есть). Демо-
# файлы тоже удаляются: они копии из demo_files.
def delete_upload(name):
    if not name:
        return
    path = Path(current_app.config['UPLOADS']) / Path(name).name
    with contextlib.suppress(OSError):
        path.unlink()


# Временный файл с загруженным текстом: with text_upload(f) as (путь, имя): … Если
# файл не выбран – (None, None). Текст потом хранится в базе, сам файл не нужен.
@contextlib.contextmanager
def text_upload(file, field='text_file'):
    if file is None or not file.filename:
        yield None, None
        return
    name = Path(file.filename.replace('\\', '/')).name
    extension = Path(name).suffix.lower()
    if extension not in db.TEXT_EXT:
        raise db.FormError('Можно загрузить только файл TXT, DOCX или PDF', field)
    descriptor, temporary_path = tempfile.mkstemp(suffix=extension)
    os.close(descriptor)
    try:
        file.save(temporary_path)
        yield temporary_path, name
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary_path)
