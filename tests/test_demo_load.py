"""El plan reparte áreas y respeta las cuotas observadas antes de admitir grupos."""
from collections import Counter
from pathlib import Path
import runpy

demo = runpy.run_path(str(Path(__file__).with_name('demo_load.py')))


def test_500_queries_balance_six_areas():
    rows = demo['cases'](500)
    counts = Counter(row['expected_area'] for row in rows)
    assert len(rows) == len({row['case_id'] for row in rows}) == 500
    assert len(counts) == 6
    assert sorted(counts.values()) == [83, 83, 83, 83, 84, 84]
    assert len({row['message'] for row in rows}) == 30


def test_first_request_is_a_single_quota_probe():
    assert demo['available'](None, 80) == (1, 0)


def test_remaining_quota_limits_concurrent_group():
    provider = {'records': [{'limits': {'anthropic-ratelimit-requests-remaining': '12',
                                      'anthropic-ratelimit-input-tokens-remaining': '14000',
                                      'anthropic-ratelimit-output-tokens-remaining': '80000'}}]}
    assert demo['available'](provider, 80)[0] == 4


def test_no_available_requests_requires_waiting():
    provider = {'records': [{'limits': {'anthropic-ratelimit-requests-remaining': '0'}}]}
    count, pause = demo['available'](provider, 80)
    assert count == 0 and pause > 0
