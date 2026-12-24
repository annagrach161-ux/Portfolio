"""Импорт текста в редактор и выгрузка рукописи в Word."""

from flask import abort, jsonify, request, send_file

import db
from common import book_or_404, get_database_connection, login_required, text_upload
from manuscript import paragraphs
from storage.files import read_chapter_document
from word_document import export_docx


# Подключает обработчики раздела «Редактор глав».
# Вызывается при создании приложения Flask.
def register(app):
    # Разбирает выбранный файл до сохранения формы главы.
    # Возвращает текст в редактор, чтобы автор мог сразу его исправить.
    @app.post('/books/<int:book_id>/chapters/import')
    @login_required
    def import_manuscript(book_id):
        book_or_404(book_id)
        try:
            with text_upload(request.files.get('text_file')) as (uploaded_file_path, uploaded_file_name):
                if not uploaded_file_path:
                    raise db.FormError('Выберите файл.')
                markup, _, _ = read_chapter_document(uploaded_file_path, uploaded_file_name)
                return jsonify(markup=markup, filename=uploaded_file_name)
        except db.FormError as error:
            return jsonify(error=str(error)), 400

    # Отдаёт сохранённую редакцию главы в формате DOCX.
    # Проверяет принадлежность книги и главы текущему автору.
    @app.get('/books/<int:book_id>/chapters/<int:chapter_id>/word')
    @login_required
    def download_chapter(book_id, chapter_id):
        book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None:
            abort(404)
        markup = chapter['markup'] or paragraphs(chapter['text'])
        return send_file(
            export_docx(markup),
            as_attachment=True,
            download_name=f'Глава {chapter["number"]}.docx',
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
