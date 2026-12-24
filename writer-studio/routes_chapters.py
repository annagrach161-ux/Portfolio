"""Просмотр, создание и редактирование глав книги."""

from flask import abort, flash, redirect, render_template, request, send_file, url_for

from io import BytesIO
from pathlib import Path

import db
from docx_preview import render_docx_preview
from common import book_or_404, get_database_connection, login_required, text_upload
from manuscript import clean_document
from manuscript import paragraphs as format_paragraphs


# Проверяет только возможность показать страницы. Для PDF-копии текстовый слой не нужен.
def validate_pdf_original(path):
    import pymupdf

    try:
        with pymupdf.open(path) as document:
            if not document.is_pdf or document.needs_pass or not len(document):
                raise ValueError('Нет доступных страниц PDF')
    except (RuntimeError, ValueError, OSError) as error:
        raise db.FormError('Не удалось открыть PDF для просмотра. Проверьте формат и пароль.', 'text_file') from error


# Выбирает главу и готовит её текст
# к отображению в режиме чтения.
def render_chapters(book, chapter_id=None):
    database_connection = get_database_connection()
    chapters = db.list_chapters(database_connection, book['id'])
    if chapter_id is None:
        selected_chapter = chapters[0] if chapters else None
    else:
        selected_chapter = next((chapter for chapter in chapters if chapter['id'] == chapter_id), None)
        if selected_chapter is None:
            abort(404)
    manuscript_document = (
        db.get_chapter(database_connection, book['id'], selected_chapter['id'])
        if selected_chapter
        else {}
    )
    chapter_text = manuscript_document.get('text')
    # Абзацы – строки текста; пустые строки между абзацами отступами рисует стиль страницы
    paragraphs = [line.strip() for line in (chapter_text or '').split('\n') if line.strip()]
    return render_template(
        'chapters.html',
        book=book,
        tab='chapters',
        chapters=chapters,
        selected_chapter=selected_chapter,
        paragraphs=paragraphs,
        markup=manuscript_document.get("markup"),
        pdf_original=database_connection.execute(
            'SELECT filename FROM chapter_pdf_originals WHERE chapter_id = ?',
            (selected_chapter['id'],),
        ).fetchone() if selected_chapter else None,
    )


# Форма главы: новая (chapter=None) или изменение названия, планируемого объёма и файла с
# текстом. Если страницу открыли со вкладки «Главы» (?back=chapters), туда же возвращаем
# после сохранения и по «Отмена».
def edit_chapter_form(book, chapter):
    return_to_chapters = request.args.get('back') == 'chapters'
    tab = 'chapters' if return_to_chapters else 'progress'
    form = {
        'title': chapter['title'] if chapter else '',
        'target_words': (chapter['target_words'] or '') if chapter else '',
        'plan': (chapter['plan'] or '') if chapter else '',
        'purpose': (chapter['purpose'] or '') if chapter else '',
    }
    markup = (chapter['markup'] or format_paragraphs(chapter['text'])) if chapter else ''
    source_name = chapter['text_file'] if chapter else ''
    revision = db.chapter_revision(chapter) if chapter else None
    manuscript_document = None
    errors = {}
    if request.method == 'POST':
        form = {
            'title': request.form.get('title', '').strip(),
            'target_words': request.form.get('target_words', '').strip(),
            'plan': request.form.get('plan', '').strip(),
            'purpose': request.form.get('purpose', '').strip(),
        }
        _validated_fields, errors = db.chapter_errors(form['title'], form['target_words'])
        revision = request.form.get('revision')
        if 'manuscript' in request.form:
            markup, plain_text = clean_document(request.form['manuscript'])
            source_name = request.form.get('source_name', '')[:255]
            manuscript_document = (markup, plain_text, source_name)
        if not errors:
            try:
                with text_upload(request.files.get('text_file')) as (
                    uploaded_file_path,
                    uploaded_file_name,
                ):
                    original_upload = request.files.get('original_pdf')
                    original_pdf = None
                    word_preview_failed = False
                    if original_upload and original_upload.filename:
                        with text_upload(original_upload) as (pdf_path, pdf_name):
                            if Path(pdf_path).suffix.lower() != '.pdf':
                                raise db.FormError('Для просмотра исходных страниц нужен PDF.')
                            validate_pdf_original(pdf_path)
                            original_pdf = (pdf_name, Path(pdf_path).read_bytes())
                    elif uploaded_file_path and Path(uploaded_file_path).suffix.lower() == '.pdf':
                        original_pdf = (uploaded_file_name, Path(uploaded_file_path).read_bytes())
                    else:
                        with text_upload(request.files.get('original_docx')) as (docx_path, docx_name):
                            if uploaded_file_path and Path(uploaded_file_path).suffix.lower() == '.docx':
                                docx_path, docx_name = uploaded_file_path, uploaded_file_name
                            if docx_path and Path(docx_path).suffix.lower() == '.docx':
                                preview = render_docx_preview(docx_path)
                                if preview is not None:
                                    original_pdf = (Path(docx_name).stem + '.pdf', preview)
                                else:
                                    word_preview_failed = True
                    saved_chapter_id = db.save_chapter(
                        get_database_connection(),
                        book['id'],
                        form['title'],
                        form['target_words'],
                        chapter['id'] if chapter else None,
                        file=uploaded_file_path,
                        file_name=uploaded_file_name,
                        plan=form['plan'],
                        purpose=form['purpose'],
                        document=None if uploaded_file_path else manuscript_document,
                        expected_revision=revision,
                        original_pdf=original_pdf,
                        replace_original=bool(uploaded_file_path) or request.form.get('replace_source') == '1',
                    )
            except db.FormError as error:
                errors[error.field or 'form'] = str(error)
            else:
                flash('Глава сохранена.' if chapter else 'Глава добавлена.', 'ok')
                if word_preview_failed:
                    flash('Текст Word сохранён. Чтобы показать страницы как в Word, приложите копию PDF в редакторе.', 'ok')
                if return_to_chapters:
                    return redirect(url_for('chapter', book_id=book['id'], chapter_id=saved_chapter_id))
                return redirect(url_for('progress', book_id=book['id']))
    return render_template(
        'chapter_form.html',
        book=book,
        tab=tab,
        chapter=chapter,
        form=form,
        errors=errors,
        back=return_to_chapters,
        revision=revision,
        markup=markup,
        source_name=source_name,
    ), (400 if errors else 200)


# Подключает просмотр, создание и редактирование глав книги.
# Вызывается при создании приложения Flask.
def register(app):
    # Открывает список глав книги и
    # выбирает первую доступную.
    @app.route('/books/<int:book_id>/chapters')
    @login_required
    def chapters(book_id):
        return render_chapters(book_or_404(book_id))

    # Открывает главу по номеру записи и
    # проверяет её принадлежность книге.
    @app.route('/books/<int:book_id>/chapters/<int:chapter_id>')
    @login_required
    def chapter(book_id, chapter_id):
        return render_chapters(book_or_404(book_id), chapter_id)

    # Создаёт форму для добавления
    # очередной главы к выбранной книге.
    @app.route('/books/<int:book_id>/chapters/new', methods=['GET', 'POST'])
    @login_required
    def chapter_new(book_id):
        return edit_chapter_form(book_or_404(book_id), None)

    @app.get('/books/<int:book_id>/chapters/<int:chapter_id>/original-pdf')
    @login_required
    def chapter_original_pdf(book_id, chapter_id):
        book_or_404(book_id)
        row = get_database_connection().execute(
            'SELECT o.filename, o.content FROM chapter_pdf_originals o '
            'JOIN chapters c ON c.id = o.chapter_id WHERE c.id = ? AND c.project_id = ?',
            (chapter_id, book_id),
        ).fetchone()
        if row is None:
            abort(404)
        response = send_file(BytesIO(row['content']), mimetype='application/pdf',
                             download_name=row['filename'], conditional=True, max_age=0)
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    # Получает сохранённую главу и
    # открывает её в редакторе автора.
    @app.route('/books/<int:book_id>/chapters/<int:chapter_id>/edit', methods=['GET', 'POST'])
    @login_required
    def chapter_edit(book_id, chapter_id):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None:
            abort(404)
        return edit_chapter_form(book, chapter)
