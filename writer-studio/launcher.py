"""Запуск «Писательской студии» без терминала.

Двойной щелчок по «Писательская студия.pyw» (или по собранному «Писательская студия.exe»):
  1. при первом запуске создаётся база и заполняется демо-данными (вход anna / angel2013);
  2. сайт запускается на этом компьютере (обычно http://localhost:5000, если порт занят — следующий свободный);
  3. сайт сразу открывается в браузере — отдельного окна подтверждения нет.
Сервер работает, пока запущен процесс программы.

Для остановки нажмите Ctrl+C в окне командной строки запуска. При запуске через PYW/EXE завершите процесс через Диспетчер задач.
Если что-то пошло не так, подробности записываются в файл instance/журнал запуска.txt.
"""

import ctypes
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import db
import seed_demo

TITLE = 'Писательская студия'
HOST = '127.0.0.1'  # сайт доступен только с этого компьютера
FIRST_PORT = 5000
LOG_NAME = 'журнал запуска.txt'

# PowerShell создаёт ярлык через стандартный объект Windows WScript.Shell.
# Пути передаются через переменные окружения — так русские буквы и пробелы в путях не ломаются.
PS_SHORTCUT = r"""
$desktop = [Environment]::GetFolderPath('Desktop')
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop ($env:WS_NAME + '.lnk')))
$link.TargetPath = $env:WS_TARGET
$link.Arguments = $env:WS_ARGS
$link.WorkingDirectory = $env:WS_DIR
$link.IconLocation = $env:WS_ICON
$link.Description = $env:WS_NAME
$link.Save()
"""


# Папка с данными программы: у .exe — папка, где
# лежит сам .exe; иначе — папка этого файла.
def program_dir():
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


# У .pyw и .exe нет окна терминала
# (sys.stdout = None): сообщения пишем в
# файл.
def redirect_output(folder):
    if sys.stdout is not None and sys.stderr is not None:
        return None
    try:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / LOG_NAME, 'w', encoding='utf-8', buffering=1)
    except OSError:  # в папку нельзя писать — сообщения просто не сохраняем
        log = open(os.devnull, 'w', encoding='utf-8')
    sys.stdout = sys.stderr = log
    return log


# ------------------------------------------------------------------ сайт
# Проверяет возможность открыть
# локальный порт до запуска сервера.
def port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
        try:
            probe_socket.bind((HOST, port))
        except OSError:
            return False
    return True


# Первый свободный порт, начиная с 5000 (5000 может
# быть занят, например, другой версией сайта).
def find_free_port(first=FIRST_PORT, attempts=20):
    for port in range(first, first + attempts):
        if port_is_free(port):
            return port
    raise RuntimeError(f'Порты {first}–{first + attempts - 1} заняты. Закройте другие запущенные сайты.')


# Создаёт демо-данные, только если демо-пользователя ещё нет в базе.
# Проверяет демо-вход и возвращает пару (логин, пароль).
def prepare_database(db_path, uploads):
    database_connection = db.connect(db_path)
    try:
        demo_account = database_connection.execute(
            'SELECT id FROM users WHERE login = ?', (seed_demo.DEMO_LOGIN,)
        ).fetchone()
        if demo_account is None:
            # Демо-пользователя нет: добавляем его и демонстрационную книгу.
            # Остальные аккаунты и их данные seed_demo не затрагивает.
            seed_demo.seed(database_connection, uploads=uploads)
        else:
            # Пользователь уже есть, но пароль мог быть изменён/повреждён в старой БД.
            # Восстанавливаем только пароль, сохраняя ID, книги, главы и сцены.
            try:
                db.check_login(database_connection, seed_demo.DEMO_LOGIN, seed_demo.DEMO_PASSWORD)
            except db.AuthError:
                db.set_user_password(database_connection, seed_demo.DEMO_LOGIN, seed_demo.DEMO_PASSWORD)
        # Контрольная проверка перед запуском сервера.
        db.check_login(database_connection, seed_demo.DEMO_LOGIN, seed_demo.DEMO_PASSWORD)
        return (seed_demo.DEMO_LOGIN, seed_demo.DEMO_PASSWORD)
    finally:
        database_connection.close()


# Запускает сайт в отдельном потоке. Возвращает
# (сервер, адрес). Остановить: server.shutdown().
def start_server(app, first_port=FIRST_PORT):
    # Werkzeug появится после установки зависимостей при первом запуске.
    from werkzeug.serving import make_server

    port = find_free_port(first_port)
    server = make_server(HOST, port, app, threaded=True)
    threading.Thread(target=server.serve_forever, name='site', daemon=True).start()
    return server, f'http://localhost:{port}'


# ------------------------------------------------------------------ ярлык на рабочем столе
# Что запускает ярлык: (программа, аргументы, значок). .exe запускает сам
# себя. Иначе — pythonw.exe (Python без окна терминала) с этим файлом.
def shortcut_target():
    program_directory = program_dir()
    if getattr(sys, 'frozen', False):
        return sys.executable, '', f'{sys.executable},0'
    python = Path(sys.executable)
    pythonw = python.with_name('pythonw.exe')
    target = pythonw if pythonw.exists() else python
    return str(target), f'"{Path(__file__).resolve()}"', str(program_directory / 'static' / 'icon.ico')


# Кладёт на рабочий стол ярлык
# «Писательская студия». Работает только в
# Windows.
def create_desktop_shortcut():
    if sys.platform != 'win32':
        raise RuntimeError('Ярлык можно создать только в Windows.')
    target, shortcut_arguments, icon = shortcut_target()
    shortcut_environment = dict(
        os.environ,
        WS_NAME=TITLE,
        WS_TARGET=target,
        WS_ARGS=shortcut_arguments,
        WS_DIR=str(program_dir()),
        WS_ICON=icon,
    )
    result = subprocess.run(
        ['powershell', '-NoProfile', '-NonInteractive', '-Command', PS_SHORTCUT],
        shortcut_environment=shortcut_environment,
        capture_output=True,
        timeout=60,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode('utf-8', 'replace') or 'PowerShell вернул ошибку')


# ------------------------------------------------------------------ окно программы
# Сообщение об ошибке в отдельном окне
# (если окна сделать нельзя — в журнал).
def show_error(message):
    print(message, file=sys.stderr)
    try:
        # Если Tkinter не установлен, сообщение всё равно останется в журнале.
        import tkinter as tkinter
        from tkinter import messagebox

        error_window = tkinter.Tk()
        error_window.withdraw()
        messagebox.showerror(TITLE, message)
        error_window.destroy()
    except Exception:
        pass


# Чтобы окно не было размытым на экранах с
# масштабом 150–200 % (в том числе в Parallels).
def make_dpi_aware():
    if sys.platform == 'win32':
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


# Запускает сайт без дополнительного окна-подтверждения. Браузер открывается
# автоматически. Процесс сервера остаётся активным, пока пользователь не завершит его (для
# BAT — Ctrl+C в окне запуска; для PYW/EXE — через Диспетчер задач).
def run_window(server, url, demo, icon=None):
    print(f'Сайт работает: {url}')
    if demo:
        print(f'Демо-вход: логин {demo[0]}, пароль {demo[1]}')
    print('Браузер откроется автоматически. Для остановки нажмите Ctrl+C в этом окне.')
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


# Запасной вариант без окна (если tkinter не
# установлен): сайт работает, пока не нажать
# Ctrl+C.
def run_console(server, url, demo):
    print(f'Сайт работает: {url}')
    if demo:
        print(f'Демо-вход: логин {demo[0]}, пароль {demo[1]}')
    print('Чтобы выключить сайт, нажмите Ctrl+C или закройте это окно.')
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


# ------------------------------------------------------------------ главное
# Подготавливает необходимые ресурсы и запускает
# программу. При ошибке сообщает причину завершения.
def main():
    program_directory = program_dir()
    redirect_output(program_directory / 'instance')
    try:
        if not getattr(sys, 'frozen', False):
            if any(importlib.util.find_spec(name) is None for name in ('flask', 'pymupdf')):
                subprocess.run(
                    [
                        sys.executable,
                        '-m',
                        'pip',
                        'install',
                        '-r',
                        str(program_directory / 'requirements.txt'),
                    ],
                    check=True,
                    stdout=sys.stdout,
                    stderr=sys.stderr,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
        # Flask загружается после установки зависимостей, а не при импорте launcher.py.
        import app as website
    except Exception as error:
        traceback.print_exc()
        show_error(
            f'Не удалось установить зависимости или запустить сайт: {error}\nЗапустите «Запустить сайт.bat» при подключении к интернету.'
        )
        return 1
    try:
        app = website.create_app()
        demo = prepare_database(app.config['DB_PATH'], app.config['UPLOADS'])
        server, url = start_server(app)
    except Exception as error:
        traceback.print_exc()
        show_error(f'Сайт не запустился: {error}\n\nПодробности — в файле instance/{LOG_NAME}')
        return 1
    run_window(server, url, demo)
    return 0


if __name__ == '__main__':
    sys.exit(main())
