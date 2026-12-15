import hashlib
import json
import sqlite3

import pytest

from api.config import settings
from demo.preparar_demo import SNAPSHOT, prepare_demo


def test_demo_installs_published_records_and_admin_access(client, monkeypatch, tmp_path):
    before = hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    backend = tmp_path / 'backend-demo'
    installed = prepare_demo(backend)
    values = dict(line.split('=', 1) for line in (backend / '.env').read_text().splitlines()
                  if line and not line.startswith('#'))
    assert values['ADMIN_PASSWORD'] == '12345678'
    assert values['ANTHROPIC_API_KEY'] == ''
    assert len(values['SECRET_KEY']) == 64
    manifest = json.loads(SNAPSHOT.with_name('manifest.json').read_text())
    assert before == manifest['sha256']
    with sqlite3.connect(installed) as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not conn.execute('PRAGMA foreign_key_check').fetchall()
        for table, count in manifest['counts'].items():
            if table != 'revisiones_pendientes':
                assert conn.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0] == count
    monkeypatch.setattr(settings, 'db_path', installed)
    monkeypatch.setattr(settings, 'admin_password', values['ADMIN_PASSWORD'])
    monkeypatch.setattr(settings, 'secret_key', values['SECRET_KEY'])
    token = client.post('/admin/login', json={'password': '12345678'}).json()['token']
    headers = {'Authorization': f'Bearer {token}'}
    tickets = client.get('/admin/tickets', headers=headers).json()
    assert tickets['total'] == manifest['counts']['tickets']
    notifications = client.get('/admin/notificaciones', headers=headers).json()
    assert notifications['total'] == manifest['counts']['notificaciones']
    assert client.get('/agent/reviews', headers=headers).json()['total'] == manifest['counts']['revisiones_pendientes']
    assert hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest() == before


@pytest.mark.parametrize('existing', ['.env', 'data/tickets_presentacion.db'])
def test_demo_never_overwrites_existing_installation(tmp_path, existing):
    path = tmp_path / existing
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'keep-existing-data')
    with pytest.raises(FileExistsError):
        prepare_demo(tmp_path)
    assert path.read_bytes() == b'keep-existing-data'


def test_each_demo_installation_has_its_own_signing_key(tmp_path):
    prepare_demo(tmp_path / 'first')
    prepare_demo(tmp_path / 'second')
    assert (tmp_path / 'first/.env').read_text() != (tmp_path / 'second/.env').read_text()
