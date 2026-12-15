"""Importa revisiones exportadas en la base configurada, con respaldo e idempotencia."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from api.config import settings
from api.db import connect, init_db
from api.services.agent_reviews import import_reviews
from src.models.train import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    data = json.loads(args.file.read_text(encoding='utf-8'))
    items = data['items']
    if not isinstance(items, list):
        raise ValueError('El exportado debe incluir una lista items.')
    source = settings.db_path.resolve()
    if not source.is_file():
        raise ValueError('La base configurada no existe; no se crea una base vacía.')
    folder = ROOT / 'respaldos'
    folder.mkdir(exist_ok=True)
    backup = folder / ('antes_importar_revisiones_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.db')
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as original:
        with sqlite3.connect(backup) as dest:
            original.backup(dest)
    init_db()
    with connect() as conn:
        added = import_reviews(conn, items)
        pending = conn.execute("SELECT COUNT(*) FROM agent_reviews WHERE status='pending'").fetchone()[0]
    print(json.dumps({'database': str(source), 'backup': str(backup),
                      'imported': added, 'pending': pending}, ensure_ascii=False))


if __name__ == '__main__':
    main()
