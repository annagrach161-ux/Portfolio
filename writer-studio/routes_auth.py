"""Вход, регистрация, выход."""

from flask import flash, g, redirect, render_template, request, session, url_for

import db
from common import get_database_connection


# Подключает обработчики раздела «Учётные
# записи». Вызывается при создании приложения
# Flask.
def register(app):
    # Открывает список книг для автора с активной
    # сессией. Гостей перенаправляет на вход.
    @app.route('/')
    def index():
        return redirect(url_for('books') if g.user else url_for('login'))

    # Показывает форму регистрации и проверяет введённые
    # данные. После создания аккаунта предлагает войти.
    @app.route('/register', methods=['GET', 'POST'], endpoint='register')
    def register_page():
        if g.user:
            return redirect(url_for('books'))
        form = {'login': ''}
        errors = {}
        if request.method == 'POST':
            form['login'] = request.form.get('login', '').strip()
            try:
                db.register_user(
                    get_database_connection(),
                    form['login'],
                    request.form.get('password', ''),
                    request.form.get('password2', ''),
                )
            except db.AuthError as error:
                errors[error.field or 'form'] = str(error)
            else:
                flash('Учётная запись создана. Войдите с новым паролем.', 'ok')
                return redirect(url_for('login', login=form['login']))
        return render_template('register.html', form=form, errors=errors), (400 if errors else 200)

    # Проверяет логин и пароль автора. Начинает новую
    # пользовательскую сессию при успешном входе.
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if g.user:
            return redirect(url_for('books'))
        form = {'login': request.args.get('login', '')}
        error = None
        if request.method == 'POST':
            form['login'] = request.form.get('login', '').strip()
            try:
                user_id = db.check_login(
                    get_database_connection(), form['login'], request.form.get('password', '')
                )
            except db.AuthError as auth_error:
                error = str(auth_error)
            else:
                session.clear()  # новая сессия после входа
                session['user_id'] = user_id
                return redirect(url_for('books'))
        return render_template('login.html', form=form, error=error), (401 if error else 200)

    # Завершает текущую сессию автора.
    # Возвращает посетителя на страницу
    # входа.
    @app.route('/logout', methods=['POST'])
    def logout():
        session.clear()
        return redirect(url_for('login'))
