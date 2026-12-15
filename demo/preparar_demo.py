"""Instala una copia de los datos publicados sin sobrescribir una instalación existente."""
from __future__ import annotations

import argparse
from pathlib import Path
import secrets
import shutil
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = Path(__file__).with_name('tickets_presentacion.db')
DEMO_PASSWORD = '12345678'


def prepare_demo(backend: Path, snapshot: Path = SNAPSHOT) -> Path:
    backend = Path(backend)
    database = backend / 'data' / 'tickets_presentacion.db'
    environment = backend / '.env'
    for existing in (environment, database):
        if existing.exists():
            raise FileExistsError(f'No se sobrescribirá {existing}. Conserva tu instalación actual.')
    # Verificar la fuente antes de crear archivos en el destino.
    with sqlite3.connect(snapshot.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('La copia de demostración no superó la comprobación de integridad.')
    database.parent.mkdir(parents=True, exist_ok=True)
    with snapshot.open('rb') as source, database.open('xb') as target:
        shutil.copyfileobj(source, target)
    # El password es público para esta demo; cada instalación genera su propia firma.
    with environment.open('x', encoding='utf-8') as target:
        target.write(
            '# Configuración local de la demostración académica. No publicar este archivo.\n'
            f'ADMIN_PASSWORD={DEMO_PASSWORD}\n'
            f'SECRET_KEY={secrets.token_hex(32)}\n'
            'DB_PATH=data/tickets_presentacion.db\n'
            'MODEL_DIR=artifacts/comparison_customers_v5\n'
            'AGENT_MODEL=claude-haiku-4-5-20251001\n'
            '# Añade una clave propia para probar los chats de recepción y administración.\n'
            'ANTHROPIC_API_KEY=\n'
        )
    return database


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directorio-backend', type=Path, default=ROOT / 'clasificador-backend')
    args = parser.parse_args()
    try:
        database = prepare_demo(args.directorio_backend)
    except (FileExistsError, ValueError, sqlite3.Error, OSError) as exc:
        parser.exit(1, f'{exc}\n')
    print(f'Base de demostración instalada: {database}')
    print('Acceso administrativo: contraseña 12345678 (sin nombre de usuario).')
    print('Para usar los chats, configura ANTHROPIC_API_KEY en el .env local del backend.')


if __name__ == '__main__':
    main()
