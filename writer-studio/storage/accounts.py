"""Проверка данных, регистрация и вход авторов."""

import hashlib
import hmac
import os
import re
import sqlite3

from .connection import FormError

LOGIN_RE = re.compile(r'[A-Za-z0-9_]{3,30}')

MIN_PASSWORD = 6


PBKDF2_ROUNDS = 200_000


class AuthError(FormError):
    """Ошибка регистрации или входа."""


# Вычисляет хеш пароля по
# индивидуальной соли учётной
# записи.
def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ROUNDS).hex()


# Создаёт пользователя и возвращает его id.
# Пароль в базу не попадает – только хеш и соль.
def register_user(database_connection, login, password, confirmed_password):
    login = (login or '').strip()
    if not LOGIN_RE.fullmatch(login):
        raise AuthError('Логин: 3–30 символов – латинские буквы, цифры и «_»', 'login')
    if len(password or '') < MIN_PASSWORD:
        raise AuthError('Пароль должен быть не короче 6 символов', 'password')
    if password != confirmed_password:
        raise AuthError('Пароли не совпадают', 'password2')
    salt = os.urandom(16)
    try:
        with database_connection:  # транзакция: commit при успехе, rollback при ошибке
            cursor = database_connection.execute(
                'INSERT INTO users (login, password_hash, salt) VALUES (?, ?, ?)',
                (login, _hash_password(password, salt), salt.hex()),
            )
    except sqlite3.IntegrityError:
        raise AuthError('Пользователь с таким логином уже существует', 'login') from None
    return cursor.lastrowid


# Заменяет пароль существующего пользователя, не
# затрагивая его книги и остальные данные.
def set_user_password(database_connection, login, password):
    if len(password or '') < MIN_PASSWORD:
        raise AuthError('Пароль должен быть не короче 6 символов', 'password')
    salt = os.urandom(16)
    with database_connection:
        cursor = database_connection.execute(
            'UPDATE users SET password_hash = ?, salt = ? WHERE login = ?',
            (_hash_password(password, salt), salt.hex(), (login or '').strip()),
        )
    return cursor.rowcount == 1


# Возвращает id пользователя. Ошибка одна на оба
# случая, чтобы не подсказывать, что именно неверно.
def check_login(database_connection, login, password):
    account_record = database_connection.execute(
        'SELECT id, password_hash, salt FROM users WHERE login = ?', ((login or '').strip(),)
    ).fetchone()
    if account_record is None:
        _hash_password(
            password or '', bytes(16)
        )  # тратим то же время, что и на проверку настоящего пароля
        raise AuthError('Неверный логин или пароль')
    if not hmac.compare_digest(
        account_record['password_hash'],
        _hash_password(password or '', bytes.fromhex(account_record['salt'])),
    ):
        raise AuthError('Неверный логин или пароль')
    return account_record['id']


# Читает идентификатор и логин
# пользователя для восстановления
# сессии.
def get_user(database_connection, user_id):
    return database_connection.execute('SELECT id, login FROM users WHERE id = ?', (user_id,)).fetchone()
