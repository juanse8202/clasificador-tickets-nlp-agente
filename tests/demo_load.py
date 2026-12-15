"""Carga por áreas conservando tickets en la base demo; requiere --execute."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
QUERIES = {
    'Soporte TI': ['No puedo ingresar a mi cuenta.', 'Mi cuenta está bloqueada al iniciar sesión.',
                   'No puedo restablecer mi contraseña.', 'La aplicación se cierra al abrirla.',
                   'La plataforma muestra un error al iniciar sesión.'],
    'Finanzas': ['Me cobraron dos veces la mensualidad.', 'La factura tiene un importe incorrecto.',
                 'Solicito el reembolso de un cobro duplicado.', 'Mi pago fue rechazado.',
                 'Necesito el recibo del pago que realicé.'],
    'Logística': ['Mi pedido no llega.', 'Necesito cambiar la dirección de entrega de mi pedido.',
                  'Quiero conocer el estado del envío de mi pedido.', 'Mi paquete llegó dañado.',
                  'El repartidor entregó mi paquete en otra dirección.'],
    'Ventas': ['Quiero una cotización para comprar un producto.', '¿Qué precio tiene este producto?',
               'Quiero información sobre los productos disponibles para comprar.',
               'Necesito una cotización para comprar diez unidades.', 'Quiero conocer las características de un producto antes de comprarlo.'],
    'Marketing': ['Quiero información sobre sus campañas publicitarias.', 'Mi cupón de descuento no funciona.',
                  'Quiero conocer las promociones vigentes.', 'Necesito información sobre el programa de fidelización.',
                  'Quiero dejar de recibir correos publicitarios.'],
    'Atención al Cliente': ['Quiero presentar un reclamo por la mala atención de un empleado.',
                            '¿Cuál es el horario de atención al cliente?',
                            'Quiero registrar una queja por el trato que recibí.',
                            'Necesito el teléfono de atención al cliente.',
                            'Quiero dejar una sugerencia sobre la atención recibida.'],
}


def cases(total):
    areas = list(QUERIES)
    return [{'case_id': i + 1, 'expected_area': areas[i % 6],
             'message': QUERIES[areas[i % 6]][(i // 6) % 5]} for i in range(total)]


def available(provider, desired):
    """Admisión conservadora entre grupos a partir del último estado observado."""
    if not provider or not provider['records']:
        return min(desired, 1), 0
    headers = provider['records'][-1].get('limits', {})
    allowed, waits = desired, []
    for name, reserve in [('requests', 2), ('input-tokens', 3500), ('output-tokens', 850)]:
        value = headers.get('anthropic-ratelimit-' + name + '-remaining')
        if value is None:
            continue
        free = max(0, int(float(value))) // reserve
        allowed = min(allowed, free)
        if free < 1:
            reset = headers.get('anthropic-ratelimit-' + name + '-reset')
            if reset:
                try:
                    waits.append(max(1, datetime.fromisoformat(reset.replace('Z', '+00:00')).timestamp() - time.time() + 2))
                except ValueError:
                    waits.append(30)
    return max(0, allowed), min(60, max(waits, default=30))


async def run(base, folder, args):
    import httpx
    report = {'date_utc': datetime.now(timezone.utc).isoformat(), 'provider': args.provider,
              'requested_total': args.total, 'planned_by_area': dict(Counter(c['expected_area'] for c in cases(args.total))),
              'database': str(args.database), 'max_cost_usd': args.max_usd,
              'results': [], 'batches': [], 'stop_reason': 'completed',
              'note': '30 textos sintéticos repetidos; no es evaluación independiente de exactitud. '
                      'HTTP loopback, un proceso, limitadores locales omitidos solo en el proceso de carga.'}
    previous_meters = []
    if args.resume_from:
        previous = json.loads(args.resume_from.read_text(encoding='utf-8'))
        if previous['database'] != str(args.database) or previous['requested_total'] != args.total:
            raise ValueError('La continuación debe usar la misma base y total.')
        report['results'] = previous['results']
        report['batches'] = previous['batches']
        report['resumed_from'] = str(args.resume_from)
        previous_meters = previous.get('previous_provider_metrics', []) + [previous['provider_metrics']]
    report['previous_provider_metrics'] = previous_meters
    previous_cost = sum(m['estimated_cost_usd'] for m in previous_meters if m)
    planned = cases(args.total)
    async with httpx.AsyncClient(base_url=base, timeout=90,
                                limits=httpx.Limits(max_connections=100)) as client:
        for _ in range(120):
            try:
                if (await client.get('/health')).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(.25)
        else:
            raise RuntimeError('No inició el proceso de carga; revisar server.log.')
        auth = await client.post('/admin/login', json={'password': 'local-load-test'})
        auth.raise_for_status()
        headers = {'Authorization': 'Bearer ' + auth.json()['token']}
        provider = None
        idle_started = None
        try:
            while len(report['results']) < len(planned):
                done = len(report['results'])
                # Primero valida las seis áreas; luego crece por etapas.
                desired = (1 if done < 6 else 2 if done < 18 else 5 if done < 48
                           else 10 if done < 108 else 20 if done < 208 else 40 if done < 328 else 80)
                desired = min(desired, args.max_concurrency, len(planned) - done)
                count, wait = (desired, 0) if args.provider == 'mock' else available(provider, desired)
                if not count:
                    idle_started = idle_started or time.monotonic()
                    if time.monotonic() - idle_started > 180:
                        report['stop_reason'] = 'quota_wait_exceeded_180_seconds'
                        break
                    print(f'Esperando cuota: {wait:.0f}s; completadas={done}', flush=True)
                    await asyncio.sleep(min(wait, 30))
                    # Los contadores son observaciones: tras el reset se hace una
                    # sola consulta de sondeo para obtener cabeceras actualizadas.
                    if wait <= 30:
                        count = 1
                    else:
                        # Reduce la espera restante contra los timestamps en available.
                        continue
                idle_started = None
                selected = planned[done:done + count]

                async def query(case):
                    start = time.perf_counter()
                    result = dict(case)
                    try:
                        response = await client.post('/agent/chat', json={'message': case['message']})
                        result['http'] = response.status_code
                        body = response.json()
                        if not isinstance(body, dict):
                            body = {}
                        result.update({key: body.get(key) for key in
                                       ('session_id', 'ticket_id', 'ticket_code', 'suggested_area', 'action', 'reason')})
                        result['expected_match'] = bool(body.get('ticket_id')) and body.get('suggested_area') == case['expected_area']
                    except Exception as exc:
                        result['error_type'] = type(exc).__name__
                        result['expected_match'] = False
                    result['seconds'] = round(time.perf_counter() - start, 3)
                    return result

                start = time.perf_counter()
                rows = await asyncio.gather(*(query(c) for c in selected))
                report['results'].extend(rows)
                times = sorted(r['seconds'] for r in rows)
                report['batches'].append({'concurrency': count, 'requests': len(rows),
                                         'seconds': round(time.perf_counter() - start, 3),
                                         'p95_seconds': times[math.ceil(.95 * len(times)) - 1],
                                         'created_tickets': sum(bool(r.get('ticket_id')) for r in rows)})
                provider = (await client.get('/__load/state')).json()['provider']
                report['provider_metrics'] = provider
                report['created_by_area'] = dict(Counter(r['suggested_area'] for r in report['results'] if r.get('ticket_id')))
                report['submitted_by_area'] = dict(Counter(r['expected_area'] for r in report['results']))
                (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps({'submitted': len(report['results']), 'concurrency': count,
                                  'tickets': sum(bool(r.get('ticket_id')) for r in report['results']),
                                  'estimated_usd': previous_cost + (provider['estimated_cost_usd'] if provider else 0),
                                  'last_p95': report['batches'][-1]['p95_seconds']}, ensure_ascii=False), flush=True)
                if provider and (provider['budget_rejections'] or any(r.get('http_status') != 200 for r in provider['records'])):
                    report['stop_reason'] = 'provider_error_or_budget_stop'
                    break
                if any(r.get('http') != 200 or r.get('reason') == 'fallo_modelo_o_herramienta' for r in rows):
                    report['stop_reason'] = 'application_error'
                    break
                await asyncio.sleep(2 if args.provider == 'anthropic' else 0)
        finally:
            reviews = await client.get('/agent/reviews', headers=headers)
            if reviews.status_code == 200:
                (folder / 'pending_reviews.json').write_text(json.dumps(reviews.json(), ensure_ascii=False, indent=2), encoding='utf-8')
                report['pending_reviews_exported'] = reviews.json().get('total')
            report['provider_metrics'] = (await client.get('/__load/state')).json()['provider']
            (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--provider', choices=['anthropic', 'mock'], default='anthropic')
    parser.add_argument('--total', type=int, default=500)
    parser.add_argument('--max-usd', type=float, default=3.5)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--resume-from', type=Path)
    parser.add_argument('--max-concurrency', type=int, default=80)
    args = parser.parse_args()
    args.database = args.database.resolve()
    allowed = (ROOT / 'clasificador-backend/data').resolve()
    if (args.database.parent != allowed or not args.database.name.startswith('tickets_demo_')
            or not args.database.is_file() or not 1 <= args.total <= 500 or not 0 < args.max_usd <= 3.5
            or not 1 <= args.max_concurrency <= 80):
        parser.error('Se requiere una base tickets_demo_ existente, 1–500 consultas y hasta USD 3,50.')
    print(json.dumps({'planned': dict(Counter(c['expected_area'] for c in cases(args.total))),
                      'database': str(args.database), 'max_usd': args.max_usd}, ensure_ascii=False), flush=True)
    if not args.execute:
        return
    folder = ROOT / 'artifacts/agent' / ('demo-load-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid4().hex[:6])
    folder.mkdir(parents=True)
    # Copia consistente previa del destino; nunca sustituye al respaldo original.
    with sqlite3.connect(args.database.as_uri() + '?mode=ro', uri=True) as source:
        with sqlite3.connect(folder / 'before.db') as dest:
            source.backup(dest)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with (folder / 'server.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--server', str(port),
                                    str(folder), args.provider, str(args.database), str(args.max_usd)],
                                   cwd=ROOT, stdout=log, stderr=log)
        try:
            report = asyncio.run(run(f'http://127.0.0.1:{port}', folder, args))
            print('Resultado:', report['stop_reason'], 'Informe:', folder / 'report.json', flush=True)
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
        server(sys.argv[2], sys.argv[3], sys.argv[4], 1000, sys.argv[5], float(sys.argv[6]))
    else:
        main()
