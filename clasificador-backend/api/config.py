"""Configuración por variables de entorno.

- MODEL_DIR: directorio del modelo dentro de la raíz del monorepo (o ruta absoluta).
  Por defecto `artifacts/comparison_customers_v5`, LR con correcciones humanas auditadas.
  Para volver al modelo v3: `MODEL_DIR=artifacts/comparison_customers_v3`.
- DB_PATH: base SQLite de tickets (por defecto `data/tickets.db` en este repositorio).
- ADMIN_PASSWORD: contraseña del administrador. Sin ella el inicio de sesión responde 503.
- SECRET_KEY: clave para firmar los tokens. Sin ella se genera una al iniciar (los tokens
  dejan de valer al reiniciar la API).
- UMBRAL_REVISION: opcional (0-1). Si se define, los tickets con confianza menor pasan a revisión
  manual. Es provisional: las probabilidades no están calibradas.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from src.models.train import ROOT

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _load_backend_env() -> None:
    """Carga pares KEY=VALUE de .env sin reemplazar variables del sistema."""
    env_path = BACKEND_ROOT / '.env'
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        key, separator, value = line.partition('=')
        key = key.strip()
        if not separator or not key or not key.replace('_', '').isalnum():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_backend_env()


def _resolve(value: str, base: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else base / path


def _threshold() -> float | None:
    raw = os.environ.get('UMBRAL_REVISION', '').strip()
    if not raw:
        return None
    value = float(raw)
    if not 0 < value < 1:
        raise ValueError('UMBRAL_REVISION debe estar entre 0 y 1.')
    return value


@dataclass
class Settings:
    model_dir: Path = field(default_factory=lambda: _resolve(
        os.environ.get('MODEL_DIR', 'artifacts/comparison_customers_v5'), ROOT))
    db_path: Path = field(default_factory=lambda: _resolve(os.environ.get('DB_PATH', 'data/tickets.db'), BACKEND_ROOT))
    admin_password: str | None = field(default_factory=lambda: os.environ.get('ADMIN_PASSWORD') or None)
    secret_key: str = field(default_factory=lambda: os.environ.get('SECRET_KEY') or secrets.token_hex(32))
    review_threshold: float | None = field(default_factory=_threshold)
    token_ttl_seconds: int = 8 * 3600
    rate_limit_per_minute: int = 10
    chat_ip_limit_per_minute: int = field(default_factory=lambda: max(
        1, int(os.environ.get('CHAT_IP_LIMIT_PER_MINUTE', '120'))))
    human_manifest: Path = ROOT / 'data/raw/custom/human_evaluation_clients_manifest.json'

    @property
    def model_path(self) -> Path:
        return self.model_dir / 'pipeline.joblib'

    @property
    def report_path(self) -> Path:
        return self.model_dir / 'report.json'

    @property
    def human_path(self) -> Path:
        return self.model_dir / 'human_clients_report.json'

    @property
    def dataset_path(self) -> Path:
        return self.model_dir / 'dataset_stats.json'

    @property
    def test_path(self) -> Path:
        return self.model_dir / 'test_report.json'


settings = Settings()
