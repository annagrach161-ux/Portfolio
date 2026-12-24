"""Настройка Flask и регистрация разделов Писательской студии."""

import hmac
import secrets
from datetime import date
from pathlib import Path

from flask import (
    Flask,
    abort,
    g,
    render_template,
    request,
    send_from_directory,
    session,
)

import db
import launcher
import routes_auth
import routes_books
import routes_chapters
import routes_characters
import routes_editor
import routes_progress
import routes_scenes
from common import get_database_connection, login_required

MONTHS = [
    'января',
    'февраля',
    'марта',
    'апреля',
    'мая',
    'июня',
    'июля',
    'августа',
    'сентября',
    'октября',
    'ноября',
    'декабря',
]
ROMAN = [(10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]


# Ключ для подписи сессий: создаётся один раз и
# хранится в instance/secret_key (в Git не попадает).
def _secret_key(instance_dir):
    path = Path(instance_dir) / 'secret_key'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding='utf-8')
    return path.read_text(encoding='utf-8').strip()


# Настраивает приложение, параметры хранения и обработку
# запросов. Подключает маршруты всех разделов студии.
def create_app(db_path=None, uploads_dir=None, secret_key=None):
    app = Flask(__name__)
    app.config['DB_PATH'] = str(db_path or db.DEFAULT_DB)
    app.config['UPLOADS'] = str(uploads_dir or db.DATA_DIR / 'uploads')
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # файлы не больше 16 МБ
    app.config['MAX_FORM_MEMORY_SIZE'] = app.config['MAX_CONTENT_LENGTH']
    app.secret_key = secret_key or _secret_key(Path(app.config['DB_PATH']).parent)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')

    # Закрывает подключение к SQLite
    # после обработки запроса.
    @app.teardown_appcontext
    def close_database_connection(_request_error):
        connection = g.pop('database_connection', None)
        if connection is not None:
            connection.close()

    # ------------------------------------------------------------ текущий пользователь
    # Восстанавливает текущего
    # пользователя по идентификатору из
    # сессии.
    @app.before_request
    def load_user():
        g.user = None
        user_id = session.get('user_id')
        if user_id is not None:
            g.user = db.get_user(get_database_connection(), user_id)
            if g.user is None:  # пользователя удалили – сессия больше не действует
                session.clear()

    # ------------------------------------------------------------ защита форм (CSRF)
    # Создаёт случайный токен формы
    # и сохраняет его в сессии.
    def csrf_token():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_hex(16)
        return session['csrf']

    # Сверяет токен каждой
    # отправленной формы с токеном
    # сессии.
    @app.before_request
    def check_csrf():
        if request.method == 'POST':
            submitted_token = request.form.get('csrf_token', '')
            if not submitted_token or not hmac.compare_digest(submitted_token, session.get('csrf', '')):
                abort(400, 'Форма устарела. Обновите страницу и попробуйте ещё раз.')

    app.jinja_env.globals['csrf_token'] = csrf_token
    app.jinja_env.globals['today'] = date.today  # в шаблонах: {{ today()|ru_date }}

    # ------------------------------------------------------------ фильтры для шаблонов
    # Выводит календарную дату с
    # русским названием месяца.
    @app.template_filter('ru_date')
    def ru_date(value):
        display_date = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
        return f'{display_date.day} {MONTHS[display_date.month - 1]} {display_date.year}'

    # Форматирует дату и время
    # записи для русского
    # интерфейса.
    @app.template_filter('ru_datetime')
    def ru_datetime(value):
        timestamp = db.parse_dt(value)
        return f'{timestamp.day} {MONTHS[timestamp.month - 1]} {timestamp.year}, {timestamp:%H:%M}'

    # Разделяет разряды числа неразрывными
    # пробелами для чтения в интерфейсе.
    @app.template_filter('num')
    def num(value):
        return f'{int(value):,}'.replace(',', ' ')

    # Выбирает русскую форму
    # существительного в зависимости от
    # числа.
    @app.template_filter('plural')
    def plural(number, one, few, many):
        number = abs(int(number))
        if number % 10 == 1 and number % 100 != 11:
            return one
        if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
            return few
        return many

    # Преобразует порядковый номер
    # главы в римскую запись.
    @app.template_filter('roman')
    def roman(number):
        number, numeral = int(number), ''
        for value, letters in [
            (1000, 'M'),
            (900, 'CM'),
            (500, 'D'),
            (400, 'CD'),
            (100, 'C'),
            (90, 'XC'),
            (50, 'L'),
            (40, 'XL'),
        ] + ROMAN:
            while number >= value:
                numeral += letters
                number -= value
        return numeral

    # ------------------------------------------------------------ страницы
    routes_auth.register(app)
    routes_books.register(app)
    routes_characters.register(app)
    routes_chapters.register(app)
    routes_progress.register(app)
    routes_editor.register(app)
    routes_scenes.register(app)

    # Обложки и изображения персонажей
    # (доступны только после входа).
    @app.route('/uploads/<path:name>')
    @login_required
    def uploads(name):
        return send_from_directory(app.config['UPLOADS'], name)

    # Показывает описание ошибки при
    # отклонении запроса к приложению.
    @app.errorhandler(400)
    def bad_request(error):
        return render_template('error.html', title='Не получилось', message=error.description), 400

    # Возвращает страницу ошибки, если
    # запрошенный ресурс недоступен.
    @app.errorhandler(404)
    def not_found(_http_error):
        return render_template(
            'error.html',
            title='Страница не найдена',
            message='Такой страницы нет. Вернитесь к списку книг.',
        ), 404

    # Сообщает о превышении допустимого
    # размера загружаемого файла.
    @app.errorhandler(413)
    def too_large(_http_error):
        return render_template(
            'error.html', title='Файл слишком большой', message='Можно загружать файлы не больше 16 МБ.'
        ), 413

    return app


if __name__ == '__main__':
    website = create_app()
    # Единая проверка БД с launcher.py: если демо-пароль неверен,
    # восстанавливаем его без удаления пользователя и его книг.
    launcher.prepare_database(website.config['DB_PATH'], website.config['UPLOADS'])
    website.run(debug=False, port=5000)
