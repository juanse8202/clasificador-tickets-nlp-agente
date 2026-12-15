"""El piloto no gasta crédito por defecto y respeta su cupo incluso en paralelo."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy
import time

import httpx
import pytest

pilot = runpy.run_path(str(Path(__file__).with_name('load_anthropic.py')))
Meter = pilot['ProviderMeter']
URL = 'https://api.anthropic.com/v1/messages'


def test_default_only_prints_plan_without_starting_server(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail('El plan por defecto no debe crear procesos ni llamar a internet.')
    monkeypatch.setattr('subprocess.Popen', forbidden)
    monkeypatch.setattr(httpx, 'post', forbidden)
    pilot['main']([])
    assert 'No se llamó al proveedor' in capsys.readouterr().out


def test_concurrent_provider_attempts_do_not_exceed_budget():
    sent = []

    def send(url, **kwargs):
        sent.append(url)
        time.sleep(.01)
        return httpx.Response(200, json={'usage': {'input_tokens': 12, 'output_tokens': 3}},
                              headers={'anthropic-ratelimit-requests-limit': '50', 'x-private': 'hidden'})
    meter = Meter(send, 5)

    def attempt(index):
        try:
            meter.post(URL, json={'model': 'test'})
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=20) as pool:
        assert sum(pool.map(attempt, range(20))) == 5
    assert len(sent) == 5
    snapshot = meter.snapshot()
    assert snapshot['attempted_calls'] == 5
    assert len(snapshot['records']) == 5
    assert snapshot['records'][0]['usage']['input_tokens'] == 12
    assert snapshot['records'][0]['limits'] == {'anthropic-ratelimit-requests-limit': '50'}


def test_provider_429_is_recorded_without_response_body():
    meter = Meter(lambda *a, **k: httpx.Response(429, json={'secret': 'not-in-report'},
                                               headers={'retry-after': '60'}), 1)
    assert meter.post(URL).status_code == 429
    record = meter.snapshot()['records'][0]
    assert record['http_status'] == 429
    assert record['limits']['retry-after'] == '60'
    assert 'not-in-report' not in str(record)


def test_timeout_counts_against_call_budget_without_logging_credentials():
    def fail(*args, **kwargs):
        raise httpx.ReadTimeout('sensitive-detail')
    meter = Meter(fail, 1)
    with pytest.raises(httpx.ReadTimeout):
        meter.post(URL)
    with pytest.raises(ValueError):
        meter.post(URL)
    record = meter.snapshot()['records'][0]
    assert record['error_type'] == 'ReadTimeout'
    assert 'sensitive-detail' not in str(record)


def test_monetary_budget_rejects_before_sending():
    def forbidden(*args, **kwargs):
        pytest.fail('El presupuesto insuficiente debe bloquear antes de gastar.')
    meter = Meter(forbidden, 1000, max_cost_usd=.001)
    with pytest.raises(ValueError, match='monetario'):
        meter.post(URL, json={'model': 'claude-haiku-4-5-20251001', 'max_tokens': 600})
    assert meter.snapshot()['attempted_calls'] == 0
    assert meter.snapshot()['budget_rejections'] == 1


def test_monetary_reservations_bound_parallel_requests():
    def send(*args, **kwargs):
        time.sleep(.1)
        return httpx.Response(200, json={'usage': {'input_tokens': 1000, 'output_tokens': 100}})
    meter = Meter(send, 1000, max_cost_usd=.02)
    def attempt(index):
        try:
            meter.post(URL, json={'model': 'claude-haiku-4-5-20251001', 'max_tokens': 600})
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=20) as pool:
        assert sum(pool.map(attempt, range(20))) == 2
    assert meter.snapshot()['estimated_cost_usd'] == .003
    assert meter.snapshot()['reserved_usd'] == 0


def test_money_guard_rejects_models_without_configured_price():
    meter = Meter(lambda *a, **k: pytest.fail('No debe enviar'), 10, max_cost_usd=3.5)
    with pytest.raises(ValueError, match='tarifas'):
        meter.post(URL, json={'model': 'another-model', 'max_tokens': 600})


@pytest.mark.parametrize('args', [['--levels', '2,1'], ['--levels', '0'],
                                ['--rounds', '0'], ['--max-calls', '0']])
def test_invalid_plan_is_rejected(args):
    with pytest.raises(SystemExit):
        pilot['parse_args'](args)
