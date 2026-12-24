"""«Мои книги»: список, создание и удаление книги."""

from datetime import date

from flask import flash, g, redirect, render_template, request, url_for

import db
from common import (
    delete_upload,
    get_database_connection,
    login_required,
    save_image,
    text_upload,
)

BOOK_FORM_FIELDS = ('title', 'description', 'target_words', 'deadline')


# Подключает обработчики раздела «Мои книги».
# Вызывается при создании приложения Flask.
def register(app):
    # Загружает список книг текущего автора
    # вместе с показателями прогресса.
    @app.route('/books')
    @login_required
    def books():
        return render_template(
            'books.html', books=db.list_books(get_database_connection(), g.user['id'])
        )

    # Проверяет поля книги и сохраняет обложку с первой
    # главой. Открывает текст главы после импорта.
    @app.route('/books/new', methods=['GET', 'POST'])
    @login_required
    def book_new():
        form = dict.fromkeys(BOOK_FORM_FIELDS, '')
        errors = {}
        if request.method == 'POST':
            form = {field: request.form.get(field, '').strip() for field in BOOK_FORM_FIELDS}
            _validated_fields, errors = db.book_errors(
                form['title'], form['target_words'], form['deadline']
            )
            if not errors:
                cover_path = None
                try:
                    cover_path = save_image(request.files.get('cover'), 'cover')
                    with text_upload(request.files.get('text_file')) as (
                        chapter_file_path,
                        chapter_file_name,
                    ):
                        book_id = db.create_book(
                            get_database_connection(),
                            g.user['id'],
                            form['title'],
                            form['description'],
                            form['target_words'],
                            form['deadline'],
                            cover_path=cover_path,
                            first_chapter_file=chapter_file_path,
                            first_chapter_file_name=chapter_file_name,
                        )
                except db.FormError as error:
                    delete_upload(cover_path)  # книга не создана – обложку не оставляем
                    errors[error.field or 'form'] = str(error)
                else:
                    if (
                        chapter_file_name
                    ):  # книга с текстом: сразу показываем «Главу 1» вместе с загруженным текстом
                        flash(
                            f'Книга «{form["title"]}» создана. «Глава 1» создана из файла «{chapter_file_name}».',
                            'ok',
                        )
                        return redirect(url_for('chapters', book_id=book_id))
                    flash(f'Книга «{form["title"]}» создана. «Глава 1» добавлена автоматически.', 'ok')
                    return redirect(url_for('books'))
        return render_template(
            'book_form.html', form=form, errors=errors, today=date.today().isoformat()
        ), (400 if errors else 200)

    # Удаляет книгу текущего автора и
    # связанные с ней изображения.
    @app.route('/books/<int:book_id>/delete', methods=['POST'])
    @login_required
    def book_delete(book_id):
        book = db.get_book(get_database_connection(), g.user['id'], book_id)
        if book is not None:
            for name in db.delete_book(get_database_connection(), g.user['id'], book_id):
                delete_upload(name)
            flash(f'Книга «{book["title"]}» удалена.', 'ok')
        return redirect(url_for('books'))
