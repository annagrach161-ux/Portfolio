import hashlib
import json

from .connection import FormError, touch_book
from pathlib import Path

from .files import _chapter_text_values, count_words, read_chapter_document
from .status import chapter_status

CHAPTER_SQL = """
SELECT c.id, c.project_id, c.number, c.title, c.plan, c.purpose, c.target_words, c.text_file,
       manuscript_word_count(c.text) AS text_words,
       COALESCE(c.text, '') <> '' AS has_text,          -- сам текст здесь не берём: он может быть большим
       -- Старая дата пока нужна только для прежнего правила статуса главы.
       (SELECT MAX(w.created_at) FROM writing_sessions w WHERE w.chapter_id = c.id) AS last_entry_at
FROM chapters c WHERE c.project_id = ? ORDER BY c.number
"""


# Главы книги с объёмом
# (words), процентом и
# статусом.
def list_chapters(database_connection, book_id, now=None):
    chapters = []
    for database_row in database_connection.execute(CHAPTER_SQL, (book_id,)):
        chapter = dict(database_row)
        chapter['words'] = chapter['text_words']  # только сохранённая рукопись
        chapter['status'] = chapter_status(
            chapter['words'], chapter['target_words'], chapter['last_entry_at'], now
        )
        chapter['percent'] = (
            min(100, chapter['words'] * 100 // chapter['target_words']) if chapter['target_words'] else 0
        )
        chapters.append(chapter)
    return chapters


# Новая глава в конец книги. Без
# названия она получит имя «Глава N».
def add_chapter(
    database_connection,
    book_id,
    title=None,
    target_words=None,
    plan=None,
    purpose=None,
    file=None,
    file_name=None,
    document=None,
    original_pdf=None,
):
    text = source_filename = None
    words = 0
    if file:
        if Path(file).suffix.lower() == '.pdf':
            document = read_chapter_document(file, file_name)
        else:
            text, source_filename, words = _chapter_text_values(file, file_name)
    with database_connection:
        # Резервируем запись до выбора номера. При одновременном
        # добавлении следующая транзакция увидит уже сохранённую главу.
        if not database_connection.in_transaction:
            database_connection.execute('BEGIN IMMEDIATE')
        number = database_connection.execute(
            'SELECT COALESCE(MAX(number), 0) + 1 FROM chapters WHERE project_id = ?', (book_id,)
        ).fetchone()[0]
        cursor = database_connection.execute(
            'INSERT INTO chapters (project_id, number, title, plan, purpose, target_words, text, text_file, text_words) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                book_id,
                number,
                (title or '').strip() or f'Глава {number}',
                plan,
                purpose,
                target_words,
                text,
                source_filename,
                words,
            ),
        )
        if document is not None:
            store_document(database_connection, cursor.lastrowid, document)
        if original_pdf is not None:
            store_pdf_original(database_connection, cursor.lastrowid, original_pdf)
        touch_book(database_connection, book_id)
    return cursor.lastrowid


# Загрузить или заменить текст главы;
# возвращает число слов в тексте.
def load_chapter_text(database_connection, chapter_id, path, file_name=None):
    if Path(path).suffix.lower() == '.pdf':
        document = read_chapter_document(path, file_name)
        with database_connection:
            store_document(database_connection, chapter_id, document)
            chapter = database_connection.execute(
                'SELECT project_id FROM chapters WHERE id = ?', (chapter_id,)
            ).fetchone()
            touch_book(database_connection, chapter['project_id'])
        return count_words(document[1])
    text, source_filename, words = _chapter_text_values(path, file_name)
    with database_connection:
        database_connection.execute(
            'UPDATE chapters SET text = ?, text_file = ?, text_words = ? WHERE id = ?',
            (text, source_filename, words, chapter_id),
        )
        book_id = database_connection.execute(
            'SELECT project_id FROM chapters WHERE id = ?', (chapter_id,)
        ).fetchone()[0]
        touch_book(database_connection, book_id)
    return words


# Считает слова только по сохранённому тексту.
# Журнал ручных начислений в объём рукописи не входит.
def chapter_words(database_connection, chapter_id):
    database_row = database_connection.execute(
        'SELECT manuscript_word_count(text) FROM chapters WHERE id = ?', (chapter_id,)
    ).fetchone()
    return database_row[0] if database_row else 0


# Читает текст, оформление и
# сведения о главе выбранной
# книги.
def get_chapter(database_connection, book_id, chapter_id):
    database_row = database_connection.execute(
        'SELECT chapters.*, chapter_documents.markup FROM chapters LEFT JOIN chapter_documents ON chapter_id = chapters.id WHERE chapters.id = ? AND project_id = ?',
        (chapter_id, book_id),
    ).fetchone()
    if database_row is None:
        return None
    chapter = dict(database_row)
    chapter['text_words'] = count_words(chapter['text'])
    return chapter


# Проверяет название и планируемый объём главы. Возвращает ((title,
# target), ошибки). Пустое название допустимо: глава получит имя «Глава
# N».
def chapter_errors(title, target_words):
    errors = {}
    title = (title or '').strip()
    target = None
    raw = str(target_words if target_words is not None else '').strip()
    if raw:
        try:
            target = int(raw)
            if target <= 0:
                errors['target_words'] = 'Должно быть больше нуля'
        except ValueError:
            errors['target_words'] = 'Введите число слов'
    return (title, target), errors


# Вычисляет отпечаток содержимого и метаданных открытой главы.
# При сохранении позволяет обнаружить изменения из другой вкладки.
def chapter_revision(chapter):
    fields = ('title', 'plan', 'purpose', 'target_words', 'text', 'text_file', 'markup')
    snapshot = json.dumps([chapter[field] for field in fields], ensure_ascii=False)
    return hashlib.sha256(snapshot.encode('utf-8')).hexdigest()


# Создаёт главу в конце книги (chapter_id=None) или меняет название и планируемый объём.
# Если передан текстовый файл, его текст сохраняется в главе, слова считаются
# автоматически.
def save_chapter(
    database_connection,
    book_id,
    title,
    target_words,
    chapter_id=None,
    file=None,
    file_name=None,
    plan=None,
    purpose=None,
    document=None,
    expected_revision=None,
    original_pdf=None,
    replace_original=False,
):
    (title, target), errors = chapter_errors(title, target_words)
    if errors:
        field = next(iter(errors))
        raise FormError(errors[field], field)
    if chapter_id is None:
        return add_chapter(
            database_connection,
            book_id,
            title,
            target,
            plan=plan,
            purpose=purpose,
            file=file,
            file_name=file_name,
            document=document,
            original_pdf=original_pdf,
        )
    values = None
    if file:
        if Path(file).suffix.lower() == '.pdf':
            document = read_chapter_document(file, file_name)
        else:
            values = _chapter_text_values(file, file_name)
    with database_connection:
        # Блокируем запись перед сравнением, чтобы между проверкой
        # и обновлением другая вкладка не успела сохранить свой текст.
        if not database_connection.in_transaction:
            database_connection.execute('BEGIN IMMEDIATE')
        chapter = get_chapter(database_connection, book_id, chapter_id)
        if chapter is None:
            raise FormError('Глава больше не доступна.', 'form')
        if expected_revision and expected_revision != chapter_revision(chapter):
            raise FormError(
                'Глава изменилась в другой вкладке. Скопируйте свои правки и откройте свежую версию.',
                'form',
            )
        database_connection.execute(
            'UPDATE chapters SET title = ?, target_words = ?, plan = ?, purpose = ? WHERE id = ? AND project_id = ?',
            (
                title or f'Глава {chapter["number"]}',
                target,
                plan or None,
                purpose or None,
                chapter_id,
                book_id,
            ),
        )
        touch_book(database_connection, book_id)
        if values is not None:
            database_connection.execute(
                "UPDATE chapters SET text = ?, text_file = ?, text_words = ? WHERE id = ?",
                (*values, chapter_id),
            )
        if document is not None:
            store_document(database_connection, chapter_id, document)
        if original_pdf is not None:
            store_pdf_original(database_connection, chapter_id, original_pdf)
        elif replace_original:
            database_connection.execute(
                'DELETE FROM chapter_pdf_originals WHERE chapter_id = ?', (chapter_id,)
            )
    return chapter_id


# Сохраняет текст, имя источника, оформление и итоговый
# объём. Работает в транзакции создания или изменения главы.
def store_document(database_connection, chapter_id, document):
    markup, text, source_name = document
    database_connection.execute(
        'UPDATE chapters SET text=?, text_words=?, text_file=? WHERE id=?',
        (text, count_words(text), source_name or None, chapter_id),
    )
    database_connection.execute(
        'INSERT OR REPLACE INTO chapter_documents(chapter_id, markup) VALUES (?,?)', (chapter_id, markup)
    )


# Хранит байты оригинала без преобразования, в той же транзакции, что и главу.
def store_pdf_original(database_connection, chapter_id, original_pdf):
    filename, content = original_pdf
    database_connection.execute(
        'INSERT OR REPLACE INTO chapter_pdf_originals(chapter_id, filename, content) VALUES (?,?,?)',
        (chapter_id, filename, content),
    )
