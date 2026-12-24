"""Запуск без терминала (launcher.py): порт, первая база с демо-данными, сайт в отдельном потоке, данные у .exe."""
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import db
import launcher
import seed_demo

PROJECT = Path(__file__).resolve().parent.parent


def test_busy_port_is_skipped():
    with socket.socket() as busy:
        busy.bind((launcher.HOST, 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert not launcher.port_is_free(port)
        assert launcher.find_free_port(port) != port


def test_first_run_creates_database_with_demo(tmp_path):
    path = tmp_path / 'instance' / 'writer_studio.db'
    assert launcher.prepare_database(path, tmp_path / 'uploads') == ('anna', 'angel2013')
    conn = db.connect(path)
    user = db.check_login(conn, 'anna', 'angel2013')
    assert [b['title'] for b in db.list_books(conn, user)] == ['Fallen Angel']
    assert (tmp_path / 'uploads' / 'fallen-angel-cover.jpg').exists()


def test_existing_database_gets_demo_user_without_losing_existing_accounts(tmp_path):
    path = tmp_path / 'writer_studio.db'
    conn = db.connect(path)
    db.register_user(conn, 'masha', 'secret123', 'secret123')
    conn.close()
    assert launcher.prepare_database(path, tmp_path / 'uploads') == ('anna', 'angel2013')
    conn = db.connect(path)
    assert {r[0] for r in conn.execute('SELECT login FROM users')} == {'masha', 'anna'}
    assert db.check_login(conn, 'masha', 'secret123')
    assert db.check_login(conn, 'anna', 'angel2013')


def test_server_starts_and_stops(tmp_path):
    from app import create_app
    app = create_app(db_path=tmp_path / 'x.db', uploads_dir=tmp_path / 'uploads', secret_key='test')
    server, url = launcher.start_server(app, first_port=5300)
    try:
        assert url.startswith('http://localhost:53')
        with urllib.request.urlopen(url.replace('localhost', '127.0.0.1') + '/login', timeout=10) as r:
            assert r.status == 200
            assert 'Писательская студия' in r.read().decode('utf-8')
    finally:
        server.shutdown()
        server.server_close()


def test_exe_keeps_data_next_to_itself(tmp_path):
    """У .exe код распакован во временную папку, а база должна лежать рядом с самим .exe."""
    fake_exe = tmp_path / 'Писательская студия.exe'
    code = ('import sys; sys.frozen = True; sys.executable = sys.argv[1]; '
            'import db; print(db.DATA_DIR); print(db.DEFAULT_DB)')
    out = subprocess.run([sys.executable, '-c', code, str(fake_exe)], cwd=PROJECT,
                         capture_output=True, text=True, encoding='utf-8', check=True).stdout.splitlines()
    assert Path(out[0]) == tmp_path
    assert Path(out[1]) == tmp_path / 'instance' / 'writer_studio.db'


def test_without_exe_data_stays_in_project_folder():
    assert db.DATA_DIR == PROJECT
    assert db.DEFAULT_DB == PROJECT / 'instance' / 'writer_studio.db'


def test_shortcut_runs_launcher_without_terminal():
    target, args, icon = launcher.shortcut_target()
    assert Path(target).name.lower() in {'pythonw.exe', Path(sys.executable).name.lower()}
    assert args == f'"{PROJECT / "launcher.py"}"'
    assert Path(icon) == PROJECT / 'static' / 'icon.ico' and Path(icon).exists()


def test_demo_login_matches_seed():
    assert (seed_demo.DEMO_LOGIN, seed_demo.DEMO_PASSWORD) == ('anna', 'angel2013')


def test_existing_demo_account_with_wrong_password_is_repaired_without_losing_data(tmp_path):
    path = tmp_path / 'writer_studio.db'
    conn = db.connect(path)
    uid = db.register_user(conn, 'anna', 'oldpass1', 'oldpass1')
    book_id = db.create_book(conn, uid, 'Моя книга', None, 1000,
                             __import__('datetime').date(2027, 1, 1))
    conn.close()

    assert launcher.prepare_database(path, tmp_path / 'uploads') == ('anna', 'angel2013')
    conn = db.connect(path)
    assert db.check_login(conn, 'ANNA', 'angel2013') == uid
    assert conn.execute('SELECT id, title FROM projects WHERE user_id = ?', (uid,)).fetchall()[0]['title'] == 'Моя книга'
    assert conn.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 1
    conn.close()
