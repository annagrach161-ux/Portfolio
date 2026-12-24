"""Демонстрационные данные: учётная запись anna / angel2013 с заполненной книгой «Fallen Angel».

Запуск:  python seed_demo.py
Скрипт можно запускать повторно: старая демо-запись удаляется и создаётся заново.
Даты записей считаются от сегодняшнего дня, поэтому статусы глав всегда выглядят как на макетах:
I и II – «готова», III – «пишется», IV – «заморожена» (нет записей 21 день), V – «не начата».
"""

import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import db

BASE_DIR = Path(__file__).resolve().parent
DEMO_LOGIN, DEMO_PASSWORD = 'anna', 'angel2013'

BOOK = dict(
    title='Fallen Angel',
    description='Архангел без крыльев живёт среди людей под именем Анна Морозова — пока браслет хранителя не привязывает её к шестикласснице Милане.',
    target_words=15000,
)

# (название, что должно произойти, роль в сюжете, план слов); тексты глав сначала пусты.
CHAPTERS = [
    (
        'Ангел-хранитель',
        'Анна получает браслет из света и заступается за Милану во дворе школы; начало их дружбы.',
        'Завязка · зима 2007/08',
        3000,
    ),
    (
        'Крылья – моя надежда',
        'Раскрывается, кто такая Анна: ангел, который ищет свои крылья. Она узнаёт всё о Милане и сближается с ней.',
        'Раскрытие героини и её цели',
        3000,
    ),
    (
        'Ангелы с пером',
        'Анну выслеживают ангелы по перу от её крыльев. Одного она убивает, второго уносит в карманное пространство и собирает его благодать — запас на будущую битву.',
        'Микаэль начинает охоту на Анну',
        3000,
    ),
    (
        'Чистилище',
        'Анна идёт через Чистилище в Рай за душой Давида — серый лес, куда Бог ссылал неудачные создания, — и попадает в засаду вампиров.',
        'Испытание',
        3000,
    ),
    ('Без названия', None, None, 3000),
]

# сцены главы II: (описание, место действия, участники)
SCENES = [
    (
        'Замерзая по дороге, Анна открывает портал в тёмном переулке и оказывается в прихожей своей квартиры.',
        'Переулок → квартира Анны',
        ['Анна'],
    ),
    (
        'Кален и Каэль докладывают: продвижение по службе идёт медленно, а Микаэль собирается перенести крылья. Анна приказывает устроить кражу.',
        'Гостиная Анны',
        ['Анна', 'Кален', 'Каэль'],
    ),
    (
        'Анна слышит молитву Миланы, ищет в рунических книгах ответ про браслет и за ночь взламывает базу школы.',
        'Комната Анны',
        ['Анна', 'Милана'],
    ),
    (
        'Утром Анна ловит Милану за капюшон у открытого люка и провожает её в школу.',
        'Двор дома Анны',
        ['Анна', 'Милана'],
    ),
    (
        'Приспешники Вадима вываливают обед Миланы в её рюкзак. Анна находит подругу в туалете и обещает, что обидчики больше не посмеют к ней '
        'подойти.',
        'Школа',
        ['Анна', 'Милана', 'Вадим'],
    ),
    (
        'Анна стирает испорченный рюкзак, поит Милану зелёным чаем и объясняет ей тему урока тремя способами.',
        'Квартира Анны',
        ['Анна', 'Милана'],
    ),
    (
        'Анна провожает Милану домой, чтобы познакомиться с её родителями. Дверь открывается — и Анна не верит своим глазам.',
        'Подъезд Миланы',
        ['Анна', 'Милана'],
    ),
]

# (имя, роль)
CHARACTERS = [
    ('Анна Морозова', 'главный'),
    ('Милана Иванова', 'главный'),
    ('Анаиэль', 'антагонист'),
    ('Микаэль', 'антагонист'),
    ('Ксюша', 'второстепенный'),
    ('Карина', 'второстепенный'),
    ('Кален', 'второстепенный'),
    ('Каэль', 'второстепенный'),
    ('Лемеонэль', 'второстепенный'),
    ('Давид', 'второстепенный'),
    ('Вадим', 'второстепенный'),
]

ANNA = dict(
    appearance='Чёрные волосы, зелёные глаза; телу 16–17 лет. В школе — белая рубашка, чёрный пуховик и ботинки; в бою — пальто, маска и катана.',
    personality='Гордая: ни у кого не просит помощи и ни перед кем не преклоняет колено. Убивает всех, кто угрожает ей или её семье. В школе — круглая отличница 10 «Б».',
    motivation='Давно хотела умереть в битве с Анаиэль, но оттягивала её, чтобы Земля прожила дольше. Полюбив Милану, решает попытаться спасти Землю.',
    goal='Охранять Милану до её совершеннолетия — 3 июля 2013 — и не дать Микаэлю приручить свои крылья.',
    inner_conflict='Хочет полного контроля, но браслет хранителя привязал её к человеку, а за перегородкой в её теле спит Анаиэль и копит скверну.',
    arc='От вынужденной опеки — к любви. В финале первой части закрывает Милану собой, погибает и воскресает по воле Бога.',
    abilities='Создание телепортов, Телепортация, Магия крови, Нить жизни, Магия огня · разрушитель, Создание иллюзий, Создание клонов, Катана и ковка, Вход в зеркальный мир',
)


# Копирует картинку из demo_files в
# uploads и возвращает имя файла для
# базы.
def _copy_demo_file(name, uploads):
    source_image_path = BASE_DIR / 'demo_files' / name
    if not source_image_path.exists():
        return None
    uploads.mkdir(parents=True, exist_ok=True)
    shutil.copy(source_image_path, uploads / name)
    return name


# Создаёт демо-пользователя и
# книгу. Возвращает id книги.
def seed(database_connection, uploads=None, now=None):
    uploads = Path(uploads or BASE_DIR / 'uploads')
    now = now or datetime.now()
    with database_connection:
        database_connection.execute(
            'DELETE FROM users WHERE login = ?', (DEMO_LOGIN,)
        )  # книги удалятся каскадно
    user_id = db.register_user(database_connection, DEMO_LOGIN, DEMO_PASSWORD, DEMO_PASSWORD)

    deadline = date(now.year + 1, 3, 1) if now.month >= 3 else date(now.year, 3, 1)
    book_id = db.create_book(
        database_connection,
        user_id,
        BOOK['title'],
        BOOK['description'],
        BOOK['target_words'],
        deadline,
        cover_path=_copy_demo_file('fallen-angel-cover.jpg', uploads),
        today=now.date(),
    )

    # главы: «Глава 1» уже создана вместе с книгой – заполняем её и добавляем остальные
    chapter_ids = []
    for chapter_index, (title, plan, purpose, target) in enumerate(CHAPTERS):
        if chapter_index == 0:
            chapter_id = database_connection.execute(
                'SELECT id FROM chapters WHERE project_id = ? AND number = 1', (book_id,)
            ).fetchone()[0]
            with database_connection:
                database_connection.execute(
                    'UPDATE chapters SET title = ?, plan = ?, purpose = ?, target_words = ? WHERE id = ?',
                    (title, plan, purpose, target, chapter_id),
                )
        else:
            chapter_id = db.add_chapter(database_connection, book_id, title, target, plan, purpose)
        chapter_ids.append(chapter_id)

    # персонажи
    character_ids = {}
    with database_connection:
        for name, role in CHARACTERS:
            extra = (
                dict(ANNA, portrait_path=_copy_demo_file('anna-morozova.jpg', uploads))
                if name == 'Анна Морозова'
                else {}
            )
            columns = ['project_id', 'name', 'role'] + list(extra)
            cursor = database_connection.execute(
                f'INSERT INTO characters ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                [book_id, name, role] + list(extra.values()),
            )
            character_ids[name.split()[0]] = (
                cursor.lastrowid
            )  # в сценах участники названы по имени: «Анна», «Милана»

    # сцены главы II и их участники
    with database_connection:
        for order, (description, location, people) in enumerate(SCENES, 1):
            cursor = database_connection.execute(
                'INSERT INTO scenes (chapter_id, order_num, description, location) VALUES (?, ?, ?, ?)',
                (chapter_ids[1], order, description, location),
            )
            database_connection.executemany(
                'INSERT INTO scene_characters (scene_id, character_id) VALUES (?, ?)',
                [(cursor.lastrowid, character_ids[person_name]) for person_name in people],
            )
        db.touch_book(database_connection, book_id, now - timedelta(minutes=5))
    return book_id


if __name__ == '__main__':
    connection = db.connect()
    seed(connection)
    book = db.list_books(connection, db.check_login(connection, DEMO_LOGIN, DEMO_PASSWORD))[0]
    print(f'Готово. Войдите на сайте: логин {DEMO_LOGIN}, пароль {DEMO_PASSWORD}')
    print(
        f'Книга «{book["title"]}»: {book["chapters"]} глав, написано {book["words"]} из {book["target_words"]} слов '
        f'({book["percent"]} %), готово глав: {book["ready"]}, статус: {book["status"]}'
    )
    sys.exit(0)
