from datetime import date, datetime

from docx_preview import render_docx_preview

from .chapters import list_chapters
from .connection import FormError, now_str
from pathlib import Path

from .chapters import store_document, store_pdf_original
from .files import _chapter_text_values, read_chapter_document
from .status import book_status


# Проверяет поля книги. Возвращает (данные, ошибки): данные – (title, target:int,
# deadline:'ГГГГ-ММ-ДД'), ошибки – словарь {имя поля: текст}; пустой словарь значит, что
# всё в порядке.
def book_errors(title, target_words, deadline, today=None):
    errors = {}
    title = (title or '').strip()
    if not title:
        errors['title'] = 'Введите название книги'
    target = None
    try:
        target = int(str(target_words).strip())
        if target <= 0:
            errors['target_words'] = 'Должно быть больше нуля'
    except (TypeError, ValueError):
        errors['target_words'] = 'Введите число слов'
    d = None
    try:
        d = deadline if isinstance(deadline, date) else date.fromisoformat(str(deadline).strip())
        if d < (today or date.today()):
            errors['deadline'] = 'Дата не может быть в прошлом'
    except ValueError:
        errors['deadline'] = 'Укажите дату окончания'
    return (title, target, d.isoformat() if d else None), errors


# То же, но бросает FormError с
# первой найденной ошибкой.
def validate_book(title, target_words, deadline, today=None):
    clean, errors = book_errors(title, target_words, deadline, today)
    for field in ('title', 'target_words', 'deadline'):
        if field in errors:
            raise FormError(errors[field], field)
    return clean


# Книга и «Глава 1» создаются в одной транзакции: либо обе записи, либо ни одной.
# Если передан текстовый файл, «Глава 1» сразу получает его текст и число слов.
def create_book(
    database_connection,
    user_id,
    title,
    description,
    target_words,
    deadline,
    cover_path=None,
    first_chapter_file=None,
    first_chapter_file_name=None,
    today=None,
):
    title, target, deadline = validate_book(title, target_words, deadline, today)
    text = source_filename = None
    words = 0
    document = None
    if first_chapter_file:
        if Path(first_chapter_file).suffix.lower() == '.pdf':
            document = read_chapter_document(first_chapter_file, first_chapter_file_name)
            source_filename = document[2]
        else:
            text, source_filename, words = _chapter_text_values(first_chapter_file, first_chapter_file_name)
    original = None
    if first_chapter_file:
        path = Path(first_chapter_file)
        if path.suffix.lower() == '.pdf':
            original = (source_filename, path.read_bytes())
        elif path.suffix.lower() == '.docx':
            preview = render_docx_preview(path)
            if preview is not None:
                original = (Path(source_filename).stem + '.pdf', preview)
    with database_connection:
        cursor = database_connection.execute(
            'INSERT INTO projects (user_id, title, description, target_words, deadline, cover_path, updated_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (
                user_id,
                title,
                (description or '').strip() or None,
                target,
                deadline,
                cover_path,
                now_str(),
            ),
        )
        book_id = cursor.lastrowid
        first_chapter = database_connection.execute(
            "INSERT INTO chapters (project_id, number, title, text, text_file, text_words) "
            "VALUES (?, 1, 'Глава 1', ?, ?, ?)",
            (book_id, text, source_filename, words),
        )
        if document is not None:
            store_document(database_connection, first_chapter.lastrowid, document)
        if original is not None:
            store_pdf_original(database_connection, first_chapter.lastrowid, original)
    return book_id


# Книга пользователя или None. Чужую книгу
# получить нельзя: всегда фильтруем по user_id.
def get_book(database_connection, user_id, book_id):
    return database_connection.execute(
        'SELECT * FROM projects WHERE id = ? AND user_id = ?', (book_id, user_id)
    ).fetchone()


# Удаляет книгу со всеми главами, сценами, персонажами и записями (каскадно). Возвращает
# имена загруженных файлов книги (обложка, изображения персонажей), чтобы убрать их из
# uploads.
def delete_book(database_connection, user_id, book_id):
    book = get_book(database_connection, user_id, book_id)
    if book is None:
        return []
    files = [book['cover_path']] if book['cover_path'] else []
    files += [
        database_row[0]
        for database_row in database_connection.execute(
            'SELECT portrait_path FROM characters WHERE project_id = ? AND portrait_path IS NOT NULL',
            (book_id,),
        )
    ]
    with database_connection:
        database_connection.execute(
            'DELETE FROM projects WHERE id = ? AND user_id = ?', (book_id, user_id)
        )
    return files


# Книги пользователя с прогрессом: words, percent,
# chapters, ready, status, days_left, characters,
# scenes.
def list_books(database_connection, user_id, now=None):
    now = now or datetime.now()
    books = []
    for database_row in database_connection.execute(
        'SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC, id DESC', (user_id,)
    ):
        book = dict(database_row)
        chapters = list_chapters(database_connection, book['id'], now)
        book['words'] = sum(chapter['words'] for chapter in chapters)
        book['percent'] = min(100, book['words'] * 100 // book['target_words'])
        book['chapters'] = len(chapters)
        book['ready'] = sum(1 for chapter in chapters if chapter['status'] == 'готова')
        book['status'] = book_status(book['updated_at'], now)
        book['days_left'] = (date.fromisoformat(book['deadline']) - now.date()).days
        book['characters'] = database_connection.execute(
            'SELECT COUNT(*) FROM characters WHERE project_id = ?', (book['id'],)
        ).fetchone()[0]
        book['scenes'] = database_connection.execute(
            'SELECT COUNT(*) FROM scenes s JOIN chapters c ON c.id = s.chapter_id '
            'WHERE c.project_id = ?',
            (book['id'],),
        ).fetchone()[0]
        books.append(book)
    return books
