"""Управление сценами глав и поиск персонажей по сценам."""

from flask import abort, flash, redirect, render_template, request, url_for

import db
from common import book_or_404, get_database_connection, login_required


# Подключает обработчики раздела «Сцены».
# Вызывается при создании приложения Flask.
def register(app):
    # Собирает сцены и список доступных
    # персонажей для выбранной главы.
    def scene_page(book, chapter, scene=None, form=None, errors=None):
        database_connection = get_database_connection()
        return render_template(
            'scenes.html',
            book=book,
            tab='chapters',
            chapter=chapter,
            scenes=db.list_scenes(database_connection, chapter['id']),
            scene=scene,
            form=form,
            errors=errors or {},
            characters=db.list_characters(database_connection, book['id']),
            selected_character_ids={
                int(character_value)
                for character_value in (form or {}).get('characters', [])
                if str(character_value).isdigit()
            },
        )

    # Проверяет доступ к книге и
    # открывает её план сцен.
    @app.route('/books/<int:book_id>/chapters/<int:chapter_id>/scenes')
    @login_required
    def scenes(book_id, chapter_id):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None:
            abort(404)
        return scene_page(book, chapter)

    # Читает описание, локацию и участников из формы.
    # Возвращает введённые значения при ошибке.
    def scene_form(book, chapter, scene=None):
        form = {
            'description': scene['description'] if scene else '',
            'location': scene['location'] if scene else '',
            'characters': scene['character_ids'] if scene else [],
        }
        errors = {}
        if request.method == 'POST':
            form = {
                'description': request.form.get('description', ''),
                'location': request.form.get('location', ''),
                'characters': request.form.getlist('characters'),
            }
            try:
                saved_scene_id = db.save_scene(
                    get_database_connection(),
                    book['id'],
                    chapter['id'],
                    form['description'],
                    form['location'],
                    form['characters'],
                    scene['id'] if scene else None,
                )
            except db.FormError as error:
                errors[error.field or 'form'] = str(error)
            else:
                flash('Сцена сохранена.' if scene else 'Сцена добавлена.', 'ok')
                return redirect(
                    url_for('scenes', book_id=book['id'], chapter_id=chapter['id'])
                    + f'#scene-{saved_scene_id}'
                )
        return scene_page(book, chapter, scene, form, errors), (400 if errors else 200)

    # Открывает форму создания сцены в
    # доступной пользователю главе.
    @app.route('/books/<int:book_id>/chapters/<int:chapter_id>/scenes/new', methods=['GET', 'POST'])
    @login_required
    def scene_new(book_id, chapter_id):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None:
            abort(404)
        return scene_form(book, chapter)

    # Загружает выбранную сцену и
    # передаёт её в форму изменения.
    @app.route(
        '/books/<int:book_id>/chapters/<int:chapter_id>/scenes/<int:scene_id>/edit',
        methods=['GET', 'POST'],
    )
    @login_required
    def scene_edit(book_id, chapter_id, scene_id):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        scene = db.get_scene(get_database_connection(), chapter_id, scene_id)
        if chapter is None or scene is None:
            abort(404)
        return scene_form(book, chapter, scene)

    # Удаляет сцену из главы и
    # возвращает автора к плану.
    @app.post('/books/<int:book_id>/chapters/<int:chapter_id>/scenes/<int:scene_id>/delete')
    @login_required
    def scene_delete(book_id, chapter_id, scene_id):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None:
            abort(404)
        db.delete_scene(get_database_connection(), book['id'], chapter_id, scene_id)
        flash('Сцена удалена.', 'ok')
        return redirect(url_for('scenes', book_id=book_id, chapter_id=chapter_id))

    # Проверяет направление и меняет
    # порядок соседних сцен в главе.
    @app.post('/books/<int:book_id>/chapters/<int:chapter_id>/scenes/<int:scene_id>/move/<direction>')
    @login_required
    def scene_move(book_id, chapter_id, scene_id, direction):
        book = book_or_404(book_id)
        chapter = db.get_chapter(get_database_connection(), book_id, chapter_id)
        if chapter is None or direction not in ('up', 'down'):
            abort(404)
        if not db.move_scene(get_database_connection(), book['id'], chapter_id, scene_id, direction):
            abort(404)
        return redirect(url_for('scenes', book_id=book_id, chapter_id=chapter_id) + f'#scene-{scene_id}')

    # Ищет упоминания персонажа
    # среди сцен открытой книги.
    @app.route('/books/<int:book_id>/scenes/search')
    @login_required
    def scenes_search(book_id):
        book = book_or_404(book_id)
        character_search_query = request.args.get('q', '').strip()
        results = db.search_character_scenes(get_database_connection(), book_id, character_search_query)
        return render_template(
            'scene_search.html', book=book, tab='chapters', query=character_search_query, results=results
        )
