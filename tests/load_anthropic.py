"""Piloto HTTP con proveedor real, aislado y con techo de llamadas.

Sin --execute solo imprime el plan; no importa la configuración ni llama al LLM.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import socket
import subprocess
import sys
import threading
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ('mi pedido no llega', 'Logística'),
    ('no puedo ingresar a mi cuenta', 'Soporte TI'),
    ('me cobraron dos veces la mensualidad', 'Finanzas'),
    ('quiero una cotización para comprar un producto', 'Ventas'),
    ('quiero presentar un reclamo por la mala atención de un empleado', 'Atención al Cliente'),
    ('quiero información sobre sus campañas publicitarias', 'Marketing'),
]


class ProviderMeter:
    """Cuenta intentos antes del envío: las llamadas paralelas no exceden el cupo."""
    def __init__(self, send, max_calls, max_cost_usd=None):
        self.send, self.max_calls = send, max_calls
        self.lock = threading.Lock()
        self.calls = 0
        self.records = []
        self.max_cost_micros = None if max_cost_usd is None else int(max_cost_usd * 1_000_000)
        self.spent_micros = 0
        self.reserved_micros = 0
        self.budget_rejections = 0

    def post(self, url, **kwargs):
        if url != 'https://api.anthropic.com/v1/messages':
            raise ValueError('El piloto solo permite el endpoint Messages de Anthropic.')
        payload = kwargs.get('json', {})
        reservation = 0
        if self.max_cost_micros is not None:
            if payload.get('model') not in {'claude-haiku-4-5-20251001', 'claude-haiku-4-5'}:
                raise ValueError('El presupuesto solo tiene tarifas para Haiku 4.5.')
            # Entrada: cota conservadora por bytes más margen de serialización;
            # salida: max_tokens. Tarifas estándar USD 1/5 por millón, sin caché.
            if 'cache_control' in json.dumps(payload):
                raise ValueError('Esta prueba presupuestada no admite caché explícita.')
            reservation = len(json.dumps(payload, ensure_ascii=False).encode('utf-8')) + 4096
            reservation += 5 * int(payload['max_tokens'])
        with self.lock:
            if self.calls >= self.max_calls:
                raise ValueError('Presupuesto de llamadas agotado en la prueba.')
            if (self.max_cost_micros is not None and
                    self.spent_micros + self.reserved_micros + reservation > self.max_cost_micros):
                self.budget_rejections += 1
                raise ValueError('Presupuesto monetario preventivo agotado en la prueba.')
            self.calls += 1
            self.reserved_micros += reservation
        started = time.perf_counter()
        record = {'model': kwargs.get('json', {}).get('model')}
        try:
            response = self.send(url, **kwargs)
            record['http_status'] = response.status_code
            record['limits'] = {key: value for key, value in response.headers.items()
                                if key.startswith('anthropic-ratelimit-') or key == 'retry-after'}
            if response.status_code == 200:
                record['usage'] = response.json().get('usage', {})
            return response
        except Exception as exc:
            # Solo tipo: no registrar claves, cuerpos ni mensajes del proveedor.
            record['error_type'] = type(exc).__name__
            raise
        finally:
            record['seconds'] = round(time.perf_counter() - started, 3)
            with self.lock:
                self.reserved_micros -= reservation
                usage = record.get('usage')
                # Ante respuesta sin consumo verificable se retiene la reserva.
                charge = (math.ceil(usage.get('input_tokens', 0) + 5 * usage.get('output_tokens', 0)
                                    + 1.25 * usage.get('cache_creation_input_tokens', 0)
                                    + .1 * usage.get('cache_read_input_tokens', 0))
                          if isinstance(usage, dict) else reservation)
                self.spent_micros += charge
                record['estimated_cost_usd'] = charge / 1_000_000
                self.records.append(record)

    def snapshot(self):
        with self.lock:
            return {'attempted_calls': self.calls, 'max_calls': self.max_calls,
                    'estimated_cost_usd': self.spent_micros / 1_000_000,
                    'reserved_usd': self.reserved_micros / 1_000_000,
                    'max_cost_usd': None if self.max_cost_micros is None else self.max_cost_micros / 1_000_000,
                    'budget_rejections': self.budget_rejections,
                    'token_totals': {key: sum(row.get('usage', {}).get(key, 0) for row in self.records)
                                     for key in ('input_tokens', 'output_tokens',
                                                 'cache_creation_input_tokens', 'cache_read_input_tokens')},
                    'records': list(self.records)}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=['anthropic', 'mock'], default='anthropic')
    parser.add_argument('--execute', action='store_true', help='Ejecutar; anthropic consume crédito real.')
    parser.add_argument('--levels', default='1,2', help='Concurrencia creciente, por ejemplo 1,2,5.')
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--max-calls', type=int, default=20, help='Techo de intentos a Anthropic, no de dólares.')
    parser.add_argument('--module', choices=['reception', 'admin'], default='reception')
    parser.add_argument('--pause', type=float, default=2, help='Segundos entre rondas.')
    parser.add_argument('--p95-target', type=float, default=10)
    args = parser.parse_args(argv)
    try:
        args.levels = [int(value) for value in args.levels.split(',')]
    except ValueError:
        parser.error('--levels debe contener enteros separados por comas.')
    if (not args.levels or sorted(set(args.levels)) != args.levels or
            not 1 <= args.levels[0] <= args.levels[-1] <= 80 or
            args.rounds < 1 or args.max_calls < 1 or args.pause < 0 or args.p95_target <= 0):
        parser.error('Usa niveles únicos crecientes entre 1 y 80, rondas y cupo positivos.')
    return args


async def measure(base, folder, args):
    import httpx
    report = {'date_utc': datetime.now(timezone.utc).isoformat(), 'provider': args.provider,
              'platform': platform.platform(), 'python': platform.python_version(),
              'plan': vars(args), 'batches': [], 'stop_reason': 'plan_completed',
              'limitations': ['Piloto breve; no demuestra capacidad sostenida.',
                              'Limitadores locales omitidos solo en el servidor temporal.',
                              'Un proceso, módulos separados; sin asignaciones confirmadas.']}
    path = '/agent/chat' if args.module == 'reception' else '/admin/assistant/chat'
    async with httpx.AsyncClient(base_url=base, timeout=180,
                                limits=httpx.Limits(max_connections=100)) as client:
        for _ in range(120):
            try:
                if (await client.get('/health')).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(.25)
        else:
            raise RuntimeError('Servidor temporal no disponible; revisar server.log.')
        response = await client.post('/admin/login', json={'password': 'local-load-test'})
        response.raise_for_status()
        headers = {'Authorization': 'Bearer ' + response.json()['token']}
        try:
            for level in args.levels:
                results = []
                for turn in range(args.rounds):
                    # Libera registros del piloto anterior, nunca sesiones del servidor habitual.
                    (await client.post('/__load/reset')).raise_for_status()
                    stats = (await client.get('/__load/state')).json()['provider']
                    # Recepción hasta dos llamadas por consulta; administración hasta siete.
                    reserve = level * (2 if args.module == 'reception' else 7)
                    if stats and stats['attempted_calls'] + reserve > args.max_calls:
                        report['stop_reason'] = 'insufficient_call_budget_for_next_round'
                        break

                    async def query(index):
                        text, area = CASES[(turn * level + index) % len(CASES)]
                        if args.module == 'admin':
                            text = '¿Cuál es la carga de trabajo de Ventas?'
                        started = time.perf_counter()
                        try:
                            response = await client.post(path, json={'message': text}, headers=headers)
                            try:
                                body = response.json()
                            except ValueError:
                                body = {}
                            if not isinstance(body, dict):
                                body = {}
                            success = response.status_code == 200 and (
                                bool(body.get('ticket_id')) and body.get('suggested_area') == area
                                if args.module == 'reception' else not body.get('error', True))
                            return {'seconds': round(time.perf_counter() - started, 3),
                                    'http': response.status_code, 'success': success,
                                    'action': body.get('action'), 'reason': body.get('reason'),
                                    'expected_area': area if args.module == 'reception' else None,
                                    'suggested_area': body.get('suggested_area')}
                        except Exception as exc:
                            return {'seconds': round(time.perf_counter() - started, 3),
                                    'http': type(exc).__name__, 'success': False}

                    started = time.perf_counter()
                    round_results = await asyncio.gather(*(query(i) for i in range(level)))
                    elapsed = time.perf_counter() - started
                    results.extend(round_results)
                    report.setdefault('rounds', []).append({'concurrency': level, 'round': turn + 1,
                                                           'seconds': round(elapsed, 3), 'results': round_results})
                    provider = (await client.get('/__load/state')).json()['provider']
                    # Errores del proveedor pueden convertirse en handoff HTTP 200 en la API.
                    provider_failed = provider and any(r.get('http_status') != 200
                                                       for r in provider['records'])
                    print(f'Concurrentes={level}, ronda={turn + 1}, '
                          f'correctas={sum(r["success"] for r in round_results)}/{level}', flush=True)
                    if provider_failed or any(not r['success'] for r in round_results):
                        report['stop_reason'] = 'provider_or_application_failure'
                        break
                    await asyncio.sleep(args.pause)
                if results:
                    times = sorted(row['seconds'] for row in results)
                    p95 = times[math.ceil(.95 * len(times)) - 1]
                    report['batches'].append({'concurrency': level, 'requests': len(results),
                                             'successes': sum(row['success'] for row in results),
                                             'p95_seconds': p95, 'max_seconds': times[-1],
                                             'statuses': dict(Counter(str(row['http']) for row in results))})
                    if p95 > args.p95_target and report['stop_reason'] == 'plan_completed':
                        report['stop_reason'] = 'p95_target_exceeded'
                if report['stop_reason'] != 'plan_completed':
                    break
        finally:
            report['provider_metrics'] = (await client.get('/__load/state')).json()['provider']
            (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


def main(argv=None):
    args = parse_args(argv)
    print(json.dumps({'plan': vars(args), 'user_requests': sum(args.levels) * args.rounds,
                      'warning': 'Anthropic consume crédito. El cupo limita llamadas, no dólares.'},
                     ensure_ascii=False), flush=True)
    if not args.execute:
        print('Plan preparado. Agrega --execute para ejecutarlo. No se llamó al proveedor.')
        return
    folder = ROOT / 'artifacts/agent' / ('provider-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid4().hex[:6])
    folder.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with (folder / 'server.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--server',
                                    str(port), str(folder), args.provider, str(args.max_calls)],
                                   cwd=ROOT, stdout=log, stderr=log)
        try:
            report = asyncio.run(measure(f'http://127.0.0.1:{port}', folder, args))
            print(json.dumps({'batches': report['batches'], 'stop_reason': report['stop_reason']}, ensure_ascii=False))
            print('Informe:', folder / 'report.json')
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--server':
        from load_agent import server
        server(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
    else:
        main()
