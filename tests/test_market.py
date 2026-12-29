import threading

import pandas as pd
import pytest

import market


def test_last_good_price_is_kept_for_a_day(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(market, '_last_good', {})
    monkeypatch.setattr(market.time, 'time', lambda: now[0])
    monkeypatch.setattr(market, '_fetch_history', lambda *key: 'price')
    assert market.get_history('A', '美股', '2024-01-01') == 'price'

    def down(*key):
        raise ConnectionError
    monkeypatch.setattr(market, '_fetch_history', down)
    assert market.get_history('A', '美股', '2024-01-01') == 'price'
    with pytest.raises(ConnectionError):  # 從來沒成功過
        market.get_history('B', '美股', '2024-01-01')
    now[0] += 86401
    with pytest.raises(ConnectionError):  # 太舊就不再沿用
        market.get_history('A', '美股', '2024-01-01')


def test_failure_is_not_retried_at_once(monkeypatch):
    now, calls = [1000.0], []
    monkeypatch.setattr(market.time, 'time', lambda: now[0])

    def broken():
        calls.append(1)
        raise ValueError('連不上')

    for wait, expected in ((0, 1), (30, 1), (31, 2)):
        now[0] += wait
        with pytest.raises(ValueError):
            market._try('test-retry', broken)
        assert len(calls) == expected
    now[0] += 61
    assert market._try('test-retry', lambda: 'ok') == 'ok'
    assert market._try('test-retry', lambda: 'again') == 'again'


def test_fetch_runs_together_and_records_failures(monkeypatch):
    gate = threading.Barrier(4, timeout=5)  # 三檔加大盤都到了才放行；一個一個跑就會逾時
    seen = []

    def fetch(symbol, *_):
        gate.wait()
        seen.append(symbol)
        if symbol == 'B':
            raise ValueError('壞掉')
        return pd.Series([1.0, 2.0]), pd.Series(dtype=float)

    monkeypatch.setattr(market, 'get_history', fetch)
    monkeypatch.setattr(market, 'get_usd_to_twd_rate', lambda: 1 / 0)
    quotes = market.fetch([{'Symbol': s, 'Market': '美股', 'Transactions': [{'Date': '2024-01-04'}]} for s in 'ABC'])
    assert sorted(seen) == ['A', 'B', 'C', 'VOO']
    assert quotes.prices == {'A': 2, 'C': 2} and list(quotes.benchmarks) == ['美股']
    assert set(quotes.failed) == {'B', 'USD'} and quotes.rate == market.FALLBACK_RATE
