from .connection import FormError, touch_book

ROLES = ['главный', 'антагонист', 'второстепенный', 'эпизодический']

CHARACTER_FIELDS = [
    'appearance',
    'personality',
    'motivation',
    'goal',
    'inner_conflict',
    'arc',
    'abilities',
]

MAX_NAME = 100

KEEP = object()


# Персонажи книги: сначала по роли (главные первыми), затем по алфавиту. query
# – часть имени без учёта регистра, role – одна из ROLES или пусто (все).
def list_characters(database_connection, book_id, query='', role=''):
    rows = [
        dict(character_record)
        for character_record in database_connection.execute(
            'SELECT * FROM characters WHERE project_id = ?', (book_id,)
        )
    ]
    search_text = (query or '').strip().casefold()
    if search_text:
        rows = [
            character_record
            for character_record in rows
            if search_text in character_record['name'].casefold()
        ]  # LIKE в SQLite не умеет кириллицу без учёта регистра
    if role in ROLES:
        rows = [character_record for character_record in rows if character_record['role'] == role]
    rows.sort(
        key=lambda character_record: (
            ROLES.index(character_record['role']),
            character_record['name'].casefold(),
        )
    )
    return rows


# Считает персонажей,
# принадлежащих выбранной
# книге.
def count_characters(database_connection, book_id):
    return database_connection.execute(
        'SELECT COUNT(*) FROM characters WHERE project_id = ?', (book_id,)
    ).fetchone()[0]


# Читает анкету по
# идентификаторам персонажа и
# книги.
def get_character(database_connection, book_id, character_id):
    character_record = database_connection.execute(
        'SELECT * FROM characters WHERE id = ? AND project_id = ?', (character_id, book_id)
    ).fetchone()
    return dict(character_record) if character_record else None


# Проверяет анкету. Возвращает (данные, ошибки).
# Обязательны имя (уникально в книге) и роль.
def character_errors(database_connection, book_id, data, character_id=None):
    errors = {}
    clean = {'name': (data.get('name') or '').strip(), 'role': (data.get('role') or '').strip()}
    for field in CHARACTER_FIELDS:
        clean[field] = (data.get(field) or '').strip() or None
    if not clean['name']:
        errors['name'] = 'Введите имя персонажа'
    elif len(clean['name']) > MAX_NAME:
        errors['name'] = 'Имя не длиннее 100 символов'
    else:
        same = [
            character_record
            for character_record in database_connection.execute(
                'SELECT id, name FROM characters WHERE project_id = ?', (book_id,)
            )
            if character_record['name'].casefold() == clean['name'].casefold()
            and character_record['id'] != character_id
        ]
        if same:
            errors['name'] = 'Персонаж с таким именем уже есть в книге'
    if clean['role'] not in ROLES:
        errors['role'] = 'Выберите роль'
    return clean, errors


# Создаёт (character_id=None) или изменяет анкету. Возвращает id персонажа.
# portrait_path: имя файла в uploads, None – убрать изображение, KEEP – не
# менять.
def save_character(database_connection, book_id, data, character_id=None, portrait_path=KEEP):
    clean, errors = character_errors(database_connection, book_id, data, character_id)
    if errors:
        field = next(iter(errors))
        raise FormError(errors[field], field)
    columns = ['name', 'role'] + CHARACTER_FIELDS
    values = [clean[c] for c in columns]
    if portrait_path is not KEEP:
        columns.append('portrait_path')
        values.append(portrait_path)
    with database_connection:
        if character_id is None:
            cursor = database_connection.execute(
                f'INSERT INTO characters (project_id, {", ".join(columns)}) '
                f'VALUES (?, {", ".join("?" * len(columns))})',
                [book_id] + values,
            )
            character_id = cursor.lastrowid
        else:
            database_connection.execute(
                f'UPDATE characters SET {", ".join(c + " = ?" for c in columns)} WHERE id = ? AND project_id = ?',
                values + [character_id, book_id],
            )
        touch_book(database_connection, book_id)
    return character_id


# В скольких сценах участвует персонаж
# (для предупреждения перед удалением).
def character_scene_count(database_connection, character_id):
    return database_connection.execute(
        'SELECT COUNT(*) FROM scene_characters WHERE character_id = ?', (character_id,)
    ).fetchone()[0]


# Удаляет анкету; связи со сценами удаляются каскадно, сами сцены остаются.
# Возвращает имя файла изображения (или None), чтобы убрать его из uploads.
def delete_character(database_connection, book_id, character_id):
    chapter = get_character(database_connection, book_id, character_id)
    if chapter is None:
        return None
    with database_connection:
        database_connection.execute(
            'DELETE FROM characters WHERE id = ? AND project_id = ?', (character_id, book_id)
        )
        touch_book(database_connection, book_id)
    return chapter['portrait_path']
