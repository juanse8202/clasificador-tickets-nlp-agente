"""Carga HTTP local aislada: python tests/load_agent.py (sin llamadas al proveedor)."""
from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import socket
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def server(port, folder, provider='mock', max_calls=20, database=None, max_cost_usd=None):
    sys.path[:0] = [str(ROOT), str(ROOT / 'clasificador-backend')]
    from api.config import settings
    settings.db_path = Path(database) if database else Path(folder) / 'tickets.db'
    settings.admin_password = 'local-load-test'
    settings.secret_key = 'isolated-load-test-only'
    settings.model_dir = ROOT / 'artifacts/comparison_customers_v5'
    from api.main import app
    from api.routers import agent, admin_assistant
    from src.agent.reception import JsonlEventLogger
    state = {'policy': False, 'delay': .15}

    class Limiter:
        def __init__(self):
            from api.routers.public import RateLimiter
            self.real = RateLimiter()

        def allow(self, *args):
            return self.real.allow(*args) if state['policy'] else True

    class FakeReception:
        provider_name = 'local_load_mock'
        model = 'simulated-150ms-per-call'

        def decide(self, messages, prediction=None):
            time.sleep(state['delay'])
            if messages[-1]['content'].startswith('REFERENCIA_'):
                return dict(action='ask', reason='prueba_detalles', message='Describe el problema.')
            return dict(action='classify', reason='prueba_concreta', message='')

        def review_prediction(self, messages, label):
            time.sleep(state['delay'])
            return dict(consistent=True, needs_clarification=False, reason='simulada')

    class FakeAdmin:
        def next_step(self, messages, observations):
            time.sleep(state['delay'])
            if not observations:
                return dict(action='tool', tool='list_areas', arguments={})
            return dict(action='finish', message='Consulta simulada terminada.')

    usage = None
    if provider == 'mock':
        agent.AnthropicDecisionModel = FakeReception
        admin_assistant.decision_model = FakeAdmin
    else:
        # Instrumentación solo en el subproceso de prueba; adaptadores originales.
        from load_anthropic import ProviderMeter
        import httpx
        usage = ProviderMeter(httpx.post, max_calls, max_cost_usd)
        httpx.post = usage.post
    agent.JsonlEventLogger = lambda path: JsonlEventLogger(Path(folder) / 'events.jsonl')
    agent.limiter = Limiter()
    admin_assistant.limiter = Limiter()

    # Estos controles existen exclusivamente en este proceso de prueba en loopback.
    @app.post('/__load/reset')
    def reset(policy: bool = False, delay: float = .15):
        agent.sessions.clear()
        agent.busy_sessions.clear()
        admin_assistant.sessions.clear()
        agent.limiter.real.reset()
        admin_assistant.limiter.real.reset()
        state.update(policy=policy, delay=delay)
        return {'ok': True}

    @app.get('/__load/state')
    def stats():
        return {'sessions': len(agent.sessions), 'provider': usage.snapshot() if usage else None}

    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(port), log_level='warning')


async def run(base, folder):
    import httpx
    report = {'date_utc': datetime.now(timezone.utc).isoformat(),
              'environment': {'platform': platform.platform(), 'python': platform.python_version(),
                              'logical_cpus': os.cpu_count(), 'workers': 1},
              'llm': 'Simulado: 150 ms por llamada; revisión semántica siempre positiva',
              'batches': []}
    async with httpx.AsyncClient(base_url=base, timeout=60,
                                limits=httpx.Limits(max_connections=120)) as client:
        for _ in range(120):
            try:
                if (await client.get('/health')).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(.25)
        else:
            raise RuntimeError('Servidor temporal no inició; revisar server.log')
        auth = await client.post('/admin/login', json={'password': 'local-load-test'})
        auth.raise_for_status()
        headers = {'Authorization': 'Bearer ' + auth.json()['token']}
        # Calienta la carga del pipeline antes de cronometrar.
        warm = await client.post('/agent/chat', json={'message': 'mi pedido no llega'})
        warm.raise_for_status()
        print('Warmup:', warm.json().get('action'), flush=True)

        async def reset(**kwargs):
            (await client.post('/__load/reset', params=kwargs)).raise_for_status()

        await reset(policy=True, delay=0)
        policy = {}
        for path, count in [('/agent/chat', 6), ('/admin/assistant/chat', 11)]:
            statuses = []
            for _ in range(count):
                response = await client.post(path, json={'message': 'mi pedido no llega'}, headers=headers)
                statuses.append(response.status_code)
            policy[path] = dict(Counter(statuses))
        report['rate_limit'] = policy
        print('Límites por IP:', policy, flush=True)

        for path in ['/agent/chat', '/admin/assistant/chat']:
            for concurrency in [1, 5, 10, 20, 40, 80]:
                await reset()
                semaphore = asyncio.Semaphore(concurrency)
                count = max(20, concurrency * 2) if concurrency <= 40 else 80
                # El registro administrativo permite como máximo 100 sesiones.
                async def request(index):
                    async with semaphore:
                        start = time.perf_counter()
                        try:
                            response = await client.post(path, json={'message': 'mi pedido no llega'}, headers=headers)
                            body = response.json()
                            ok = (response.status_code == 200 and
                                  (bool(body.get('ticket_id')) if path == '/agent/chat'
                                   else not body.get('error', True)))
                            return time.perf_counter() - start, str(response.status_code), ok
                        except Exception as exc:
                            return time.perf_counter() - start, type(exc).__name__, False
                start = time.perf_counter()
                results = await asyncio.gather(*(request(i) for i in range(count)))
                elapsed = time.perf_counter() - start
                timings = sorted(r[0] for r in results)
                row = dict(path=path, concurrency=concurrency, requests=count,
                           seconds=round(elapsed, 3), requests_per_second=round(count / elapsed, 2),
                           p50_seconds=round(timings[len(timings)//2], 3),
                           p95_seconds=round(timings[min(len(timings)-1, int(len(timings)*.95))], 3),
                           max_seconds=round(max(timings), 3),
                           statuses=dict(Counter(r[1] for r in results)),
                           successful_operations=sum(r[2] for r in results))
                report['batches'].append(row)
                print(json.dumps(row), flush=True)

        await reset(delay=.02)
        semaphore = asyncio.Semaphore(20)
        async def conversation(index):
            async with semaphore:
                marker = 'REFERENCIA_' + uuid4().hex
                first = await client.post('/agent/chat', json={'message': marker})
                first.raise_for_status()
                sid = first.json()['session_id']
                second = await client.post('/agent/chat', json={
                    'message': 'mi pedido no llega', 'session_id': sid})
                second.raise_for_status()
                return marker, sid, second.json()
        conversations = await asyncio.gather(*(conversation(i) for i in range(40)))
        with sqlite3.connect(folder / 'tickets.db') as db:
            texts = [row[0] for row in db.execute('SELECT mensaje FROM tickets')]
        correct = sum(1 for marker, sid, result in conversations
                      if result.get('ticket_id') and any(marker in t and t.count('REFERENCIA_') == 1
                                                        and 'mi pedido no llega' in t for t in texts))
        report['isolation'] = {'conversations': 40, 'correct_ticket_histories': correct,
                               'distinct_sessions': len({r[1] for r in conversations})}
        print('Aislamiento:', report['isolation'], flush=True)

        await reset(delay=0)
        async def open_session(index):
            async with semaphore:
                response = await client.post('/agent/chat', json={'message': 'REFERENCIA_' + str(index)})
                response.raise_for_status()
                return response.json()['session_id']
        ids = []
        for index in range(500):
            ids.append(await open_session(index))
        before = (await client.get('/__load/state')).json()
        oldest = await client.post('/agent/chat', json={'session_id': ids[0], 'message': 'REFERENCIA_CONTINUAR'})
        after = (await client.get('/__load/state')).json()
        overflow = await client.post('/agent/chat', json={'message': 'REFERENCIA_EXCESO'})
        report['session_boundary'] = {'before': before, 'continue_oldest_http': oldest.status_code,
                                      'after': after, 'new_session_when_full_http': overflow.status_code}
        assert oldest.status_code == 200 and after['sessions'] == 500
        assert overflow.status_code == 429
        print('Borde 500:', report['session_boundary'], flush=True)
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--server':
        server(sys.argv[2], sys.argv[3])
    else:
        folder = ROOT / 'artifacts/agent' / ('load-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        folder.mkdir(parents=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with (folder / 'server.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--server',
                                        str(port), str(folder)], cwd=ROOT, stdout=log, stderr=log)
            try:
                asyncio.run(run(f'http://127.0.0.1:{port}', folder))
                print('Informe:', folder / 'report.json', flush=True)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
