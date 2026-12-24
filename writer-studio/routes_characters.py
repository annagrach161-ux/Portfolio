"""Вкладка «Персонажи»: список с поиском и фильтром, анкета (просмотр), создание, изменение, удаление.

Анкета открывается для чтения. Чтобы её изменить, нужно нажать «Редактировать» – откроется страница
изменения (/edit). Изменения попадают в базу только по кнопке «Сохранить».
"""

from flask import abort, flash, redirect, render_template, request, url_for

import db
from common import (
    book_or_404,
    delete_upload,
    get_database_connection,
    login_required,
    save_image,
)

ROLE_TABS = [
    ('', 'Все'),
    ('главный', 'Главные'),
    ('второстепенный', 'Второстепенные'),
    ('антагонист', 'Антагонисты'),
    ('эпизодический', 'Эпизодические'),
]
CHARACTER_FORM_FIELDS = ['name', 'role'] + db.CHARACTER_FIELDS
# Текстовые поля анкеты в том порядке, в каком они показываются: (поле, подпись, подсказка в форме)
SHEET_FIELDS = [
    ('appearance', 'Внешность', 'Как выглядит: возраст, черты, одежда'),
    ('personality', 'Характер', 'Каков по характеру, как ведёт себя с другими'),
    ('motivation', 'Мотивация', 'Что им движет'),
    ('goal', 'Цель', 'Чего хочет добиться в книге'),
    ('inner_conflict', 'Внутренний конфликт', 'Что мешает изнутри'),
    ('arc', 'Арка', 'Кем был в начале → кем стал в конце'),
]


# Подключает обработчики раздела «Персонажи».
# Вызывается при создании приложения Flask.
def register(app):
    # Собирает список персонажей с учётом поиска и фильтра.
    # Показывает анкету выбранного персонажа или форму редактирования.
    def render_character_page(
        book,
        selected_character=None,
        form=None,
        errors=None,
        is_new=False,
        editing=False,
        response_status=200,
    ):
        search_query, role_filter = request.args.get('q', '').strip(), request.args.get('role', '')
        database_connection = get_database_connection()
        return render_template(
            'characters.html',
            book=book,
            tab='characters',
            characters=db.list_characters(database_connection, book['id'], search_query, role_filter),
            total=db.count_characters(database_connection, book['id']),
            search_query=search_query,
            role_filter=role_filter,
            role_tabs=ROLE_TABS,
            roles=db.ROLES,
            sheet_fields=SHEET_FIELDS,
            selected_character=selected_character,
            form=form,
            errors=errors or {},
            is_new=is_new,
            editing=editing,
            scene_count=db.character_scene_count(database_connection, selected_character['id'])
            if selected_character
            else 0,
        ), response_status

    # Собирает поля анкеты персонажа
    # и удаляет крайние пробелы.
    def read_form():
        return {field: request.form.get(field, '').strip() for field in CHARACTER_FORM_FIELDS}

    # Поиск и фильтр по роли сохраняются при
    # переходе между просмотром и изменением.
    def keep_filters():
        return {'q': request.args.get('q') or None, 'role': request.args.get('role') or None}

    # Открывает список и анкету
    # персонажей доступной пользователю
    # книги.
    @app.route('/books/<int:book_id>/characters')
    @login_required
    def characters(book_id):
        return render_character_page(book_or_404(book_id))

    # Проверяет новую анкету и
    # сохраняет данные вместе с
    # портретом.
    @app.route('/books/<int:book_id>/characters/new', methods=['GET', 'POST'])
    @login_required
    def character_new(book_id):
        book = book_or_404(book_id)
        form = dict.fromkeys(CHARACTER_FORM_FIELDS, '')
        form['role'] = 'второстепенный'
        errors = {}
        if request.method == 'POST':
            form = read_form()
            _validated_fields, errors = db.character_errors(get_database_connection(), book_id, form)
            if not errors:
                portrait_path = None
                try:
                    portrait_path = save_image(request.files.get('portrait'), 'portrait')
                    new_character_id = db.save_character(
                        get_database_connection(), book_id, form, portrait_path=portrait_path
                    )
                except db.FormError as error:
                    delete_upload(portrait_path)
                    errors[error.field or 'form'] = str(error)
                else:
                    flash(f'Персонаж «{form["name"]}» сохранён.', 'ok')
                    return redirect(url_for('character', book_id=book_id, character_id=new_character_id))
        return render_character_page(
            book, form=form, errors=errors, is_new=True, response_status=400 if errors else 200
        )

    # Анкета для чтения. Здесь ничего нельзя
    # изменить – только нажать «Редактировать».
    @app.route('/books/<int:book_id>/characters/<int:character_id>')
    @login_required
    def character(book_id, character_id):
        book = book_or_404(book_id)
        selected_character = db.get_character(get_database_connection(), book_id, character_id)
        if selected_character is None:
            abort(404)
        return render_character_page(book, selected_character=selected_character)

    # Изменение анкеты. Сохраняется только
    # после нажатия «Сохранить» (POST).
    @app.route('/books/<int:book_id>/characters/<int:character_id>/edit', methods=['GET', 'POST'])
    @login_required
    def character_edit(book_id, character_id):
        book = book_or_404(book_id)
        selected_character = db.get_character(get_database_connection(), book_id, character_id)
        if selected_character is None:
            abort(404)
        form = {field: selected_character[field] or '' for field in CHARACTER_FORM_FIELDS}
        errors = {}
        if request.method == 'POST':
            form = read_form()
            _validated_fields, errors = db.character_errors(
                get_database_connection(), book_id, form, character_id
            )
            if not errors:
                portrait_path = None
                try:
                    portrait_path = save_image(request.files.get('portrait'), 'portrait')
                    db.save_character(
                        get_database_connection(),
                        book_id,
                        form,
                        character_id,
                        portrait_path=portrait_path if portrait_path else db.KEEP,
                    )
                except db.FormError as error:
                    delete_upload(portrait_path)
                    errors[error.field or 'form'] = str(error)
                else:
                    if portrait_path:
                        delete_upload(
                            selected_character['portrait_path']
                        )  # старое изображение больше не нужно
                    flash('Сохранено.', 'ok')
                    return redirect(
                        url_for(
                            'character', book_id=book_id, character_id=character_id, **keep_filters()
                        )
                    )
        return render_character_page(
            book,
            selected_character=selected_character,
            form=form,
            errors=errors,
            editing=True,
            response_status=400 if errors else 200,
        )

    # Удаляет выбранного персонажа и
    # изображение его портрета.
    @app.route('/books/<int:book_id>/characters/<int:character_id>/delete', methods=['POST'])
    @login_required
    def character_delete(book_id, character_id):
        book_or_404(book_id)
        selected_character = db.get_character(get_database_connection(), book_id, character_id)
        if selected_character is not None:
            delete_upload(db.delete_character(get_database_connection(), book_id, character_id))
            flash(f'Персонаж «{selected_character["name"]}» удалён.', 'ok')
        return redirect(url_for('characters', book_id=book_id))
