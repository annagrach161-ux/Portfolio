import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db                       # noqa: E402
from app import create_app      # noqa: E402


@pytest.fixture
def conn(tmp_path):
    """Отдельная тестовая база: рабочая база тестами не открывается."""
    c = db.connect(tmp_path / 'test_writer_studio.db')
    yield c
    c.close()


@pytest.fixture
def app(tmp_path):
    return create_app(db_path=tmp_path / 'test_writer_studio.db', uploads_dir=tmp_path / 'uploads', secret_key='test')


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def post(client):
    """POST с правильным csrf-токеном (как это делает браузер, отправляя форму со страницы)."""
    def _post(url, data=None, **kwargs):
        client.get('/login')
        with client.session_transaction() as s:
            token = s.setdefault('csrf', 'test-token')
        return client.post(url, data={**(data or {}), 'csrf_token': token}, **kwargs)
    return _post
