"""Вкладка «Прогресс»: показатели книги и объём сохранённого текста глав."""

from flask import render_template

import db
from common import book_or_404, get_database_connection, login_required


# Подключает обработчики раздела «Прогресс».
# Вызывается при создании приложения Flask.
def register(app):
    # Собирает статистику глав и
    # показывает выполнение плана
    # книги.
    @app.route('/books/<int:book_id>/progress')
    @login_required
    def progress(book_id):
        book = book_or_404(book_id)
        return render_template(
            'progress.html',
            book=book,
            tab='progress',
            progress_summary=db.book_progress(get_database_connection(), book),
        )
