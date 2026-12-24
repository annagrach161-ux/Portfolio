from .connection import FormError, touch_book

MAX_SCENE_DESCRIPTION = 500


# Сцены главы по порядку с
# именами персонажей.
def list_scenes(database_connection, chapter_id):
    rows = []
    for database_row in database_connection.execute(
        'SELECT * FROM scenes WHERE chapter_id = ? ORDER BY order_num, id', (chapter_id,)
    ):
        scene = dict(database_row)
        scene['characters'] = [
            dict(database_row)
            for database_row in database_connection.execute(
                'SELECT c.id, c.name, c.role FROM scene_characters sc '
                'JOIN characters c ON c.id = sc.character_id WHERE sc.scene_id = ? ORDER BY c.name COLLATE NOCASE',
                (scene['id'],),
            )
        ]
        rows.append(scene)
    return rows


# Получает сцену выбранной главы и
# идентификаторы её участников.
def get_scene(database_connection, chapter_id, scene_id):
    database_row = database_connection.execute(
        'SELECT * FROM scenes WHERE id = ? AND chapter_id = ?', (scene_id, chapter_id)
    ).fetchone()
    if not database_row:
        return None
    scene = dict(database_row)
    scene['character_ids'] = [
        database_row[0]
        for database_row in database_connection.execute(
            'SELECT character_id FROM scene_characters WHERE scene_id = ?', (scene_id,)
        )
    ]
    return scene


# Создать/изменить сцену. Персонажи
# проверяются на принадлежность этой
# книге.
def save_scene(
    database_connection, book_id, chapter_id, description, location='', character_ids=(), scene_id=None
):
    description = (description or '').strip()
    location = (location or '').strip()
    if not description:
        raise FormError('Опишите, что происходит в сцене', 'description')
    if len(description) > MAX_SCENE_DESCRIPTION:
        raise FormError('Описание должно быть не длиннее 500 символов', 'description')
    if len(location) > 150:
        raise FormError('Место действия должно быть не длиннее 150 символов', 'location')
    ids = []
    for raw in character_ids or []:
        try:
            participant_id = int(raw)
        except (TypeError, ValueError):
            raise FormError('Выберите персонажей из списка', 'characters') from None
        if participant_id not in ids:
            ids.append(participant_id)
    valid = {
        database_row[0]
        for database_row in database_connection.execute(
            'SELECT id FROM characters WHERE project_id = ?', (book_id,)
        )
    }
    if any(participant_id not in valid for participant_id in ids):
        raise FormError('Один из персонажей не относится к этой книге', 'characters')
    with database_connection:
        if scene_id is None:
            order_num = database_connection.execute(
                'SELECT COALESCE(MAX(order_num), 0) + 1 FROM scenes WHERE chapter_id = ?', (chapter_id,)
            ).fetchone()[0]
            cursor = database_connection.execute(
                'INSERT INTO scenes (chapter_id, order_num, description, location) VALUES (?, ?, ?, ?)',
                (chapter_id, order_num, description, location or None),
            )
            scene_id = cursor.lastrowid
        else:
            database_connection.execute(
                'UPDATE scenes SET description = ?, location = ? WHERE id = ? AND chapter_id = ?',
                (description, location or None, scene_id, chapter_id),
            )
            database_connection.execute('DELETE FROM scene_characters WHERE scene_id = ?', (scene_id,))
        database_connection.executemany(
            'INSERT INTO scene_characters (scene_id, character_id) VALUES (?, ?)',
            [(scene_id, participant_id) for participant_id in ids],
        )
        touch_book(database_connection, book_id)
    return scene_id


# Удаляет сцену и восстанавливает
# последовательную нумерацию оставшихся
# сцен.
def delete_scene(database_connection, book_id, chapter_id, scene_id):
    scene = get_scene(database_connection, chapter_id, scene_id)
    if scene is None:
        return False
    with database_connection:
        database_connection.execute(
            'DELETE FROM scenes WHERE id = ? AND chapter_id = ?', (scene_id, chapter_id)
        )
        for position, database_row in enumerate(
            database_connection.execute(
                'SELECT id FROM scenes WHERE chapter_id = ? ORDER BY order_num, id', (chapter_id,)
            ).fetchall(),
            1,
        ):
            database_connection.execute(
                'UPDATE scenes SET order_num = ? WHERE id = ?', (position, database_row['id'])
            )
        touch_book(database_connection, book_id)
    return True


# Переместить сцену на одну
# позицию вверх/вниз.
def move_scene(database_connection, book_id, chapter_id, scene_id, direction):
    rows = database_connection.execute(
        'SELECT id, order_num FROM scenes WHERE chapter_id = ? ORDER BY order_num, id', (chapter_id,)
    ).fetchall()
    index = next(
        (position for position, database_row in enumerate(rows) if database_row['id'] == scene_id), None
    )
    if index is None:
        return False
    other = index - 1 if direction == 'up' else index + 1
    if not 0 <= other < len(rows):
        return True
    with database_connection:
        database_connection.execute(
            'UPDATE scenes SET order_num = ? WHERE id = ?', (rows[other]['order_num'], scene_id)
        )
        database_connection.execute(
            'UPDATE scenes SET order_num = ? WHERE id = ?', (rows[index]['order_num'], rows[other]['id'])
        )
        touch_book(database_connection, book_id)
    return True


# Найти сцены персонажа во всех главах
# книги, сохраняя порядок глав и сцен.
def search_character_scenes(database_connection, book_id, query):
    search_text = (query or '').strip().casefold()
    if not search_text:
        return []
    rows = database_connection.execute(
        'SELECT DISTINCT s.*, c.id AS chapter_id, c.number AS chapter_number, c.title AS chapter_title '
        'FROM scene_characters sc JOIN characters p ON p.id = sc.character_id '
        'JOIN scenes s ON s.id = sc.scene_id JOIN chapters c ON c.id = s.chapter_id '
        'WHERE c.project_id = ? ORDER BY c.number, s.order_num, s.id',
        (book_id,),
    ).fetchall()
    result = []
    for database_row in rows:
        names = [
            database_row['name']
            for database_row in database_connection.execute(
                'SELECT p.name FROM scene_characters sc JOIN characters p ON p.id = sc.character_id '
                'WHERE sc.scene_id = ? ORDER BY p.name',
                (database_row['id'],),
            )
        ]
        if any(search_text in name.casefold() for name in names):
            item = dict(database_row)
            item['characters'] = names
            result.append(item)
    return result
