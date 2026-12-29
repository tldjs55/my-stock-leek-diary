"""抓行情與匯率，只負責拿資料，不計算損益。失敗時拋出例外，讓失敗結果不會被 st.cache_data 記住。"""
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

import portfolio as pf


def _tickers(symbol, market):
    # 台股先試上市，再試上櫃
    return [symbol] if market == '美股' else [f'{symbol}.TW', f'{symbol}.TWO']


# 過期後先沿用舊股價，在背景更新，畫面不用等
@st.cache_data(ttl=300, show_spinner=False, refresh_mode='background')
def _fetch_history(symbol, market, start):
    """回傳 (收盤價, 分割)。收盤價已還原分割、未還原股息，與損益算法一致。"""
    for ticker in _tickers(symbol, market):
        history = yf.Ticker(ticker).history(start=start, auto_adjust=False)
        if not history.empty and history['Close'].notna().any():
            history.index = history.index.tz_localize(None).normalize()
            close = history['Close'].dropna()
            close = close[close > 0]
            splits = history['Stock Splits']
            splits = splits[splits > 0]
            if pf.has_unapplied_split(close, splits):
                raise ValueError('股票剛分割，資料源的股價還沒調整完成，請稍後再看')
            return close, splits
    raise ValueError(f'找不到 {symbol} 的行情')


_last_good = {}  # 上次成功的結果與時間
_failed = {}  # 剛失敗的時間與原因
RETRY_SECONDS = 60
FALLBACK_RATE = 30  # 拿不到匯率時先用這個


def _try(key, fetch):
    """失敗後先等一分鐘再重試，資料源壞掉時才不會每點一下畫面就重等一次。"""
    when, error = _failed.get(key, (0, None))
    if error and time.time() - when < RETRY_SECONDS:
        raise error.with_traceback(None)
    try:
        result = fetch()
    except Exception as e:
        _failed[key] = (time.time(), e)
        raise
    _failed.pop(key, None)
    return result


def get_history(symbol, market, start):
    """收盤價與分割。資料源暫時連不上時，沿用一天內成功過的結果，持股才不會突然消失。"""
    key = (symbol, market, start)
    try:
        result = _try(key, lambda: _fetch_history(*key))
    except Exception:
        saved, result = _last_good.get(key, (0, None))
        if result is None or time.time() - saved > 86400:
            raise
        return result
    _last_good[key] = (time.time(), result)
    return result


@dataclass(frozen=True)
class Quote:
    close: pd.Series
    splits: pd.Series

    @property
    def price(self):
        return float(self.close.iloc[-1])


@dataclass
class Quotes:
    """一次抓好的所有行情。抓不到的不會出現在 stocks 和 benchmarks，原因記在 failed。"""
    stocks: dict = field(default_factory=dict)  # 代號 -> Quote
    benchmarks: dict = field(default_factory=dict)  # 市場 -> 大盤收盤價
    rate: float = FALLBACK_RATE
    failed: dict = field(default_factory=dict)  # 代號、市場或 'USD' -> 原因

    @property
    def prices(self):
        return {symbol: quote.price for symbol, quote in self.stocks.items()}


def quote(symbol, market, transactions):
    """一檔股票的行情，涵蓋所有交易，至少半年。"""
    first = min([date.fromisoformat(t['Date']) for t in transactions] + [date.today() - timedelta(days=180)])
    return Quote(*get_history(symbol, market, (first - timedelta(days=10)).isoformat()))


def fetch(portfolio):
    """同時抓好每檔股票、對照的大盤與匯率。"""
    markets = {s['Market']: [t for each in portfolio if each['Market'] == s['Market'] for t in each['Transactions']] for s in portfolio}
    quotes = Quotes()

    def put(place, key, job):
        try:
            place[key] = job()
        except Exception as e:
            quotes.failed[key] = e

    rates = {}
    jobs = [lambda s=s: put(quotes.stocks, s['Symbol'], lambda: quote(s['Symbol'], s['Market'], s['Transactions'])) for s in portfolio]
    jobs += [lambda name=name, trades=trades: put(quotes.benchmarks, name, lambda: quote(pf.BENCHMARKS[name][0], name, trades).close)
             for name, trades in markets.items()]
    if '美股' in markets:
        jobs.append(lambda: put(rates, 'USD', get_usd_to_twd_rate))
    context = get_script_run_ctx()
    with ThreadPoolExecutor(8, initializer=lambda: add_script_run_ctx(ctx=context)) as pool:
        list(pool.map(lambda job: job(), jobs))
    quotes.rate = rates.get('USD', FALLBACK_RATE)
    return quotes


@st.cache_data(ttl=86400, show_spinner=False)
def find_stock(symbol):
    """依代號判斷市場並查詢名稱：數字開頭為台股，其餘為美股。"""
    market = '台股' if symbol[0].isdigit() else '美股'
    for ticker in _tickers(symbol, market):
        info = yf.Ticker(ticker).info or {}
        name = info.get('shortName') or info.get('longName')
        if name:
            return name, market
    raise ValueError(f'找不到 {symbol}')


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_rate():
    response = requests.get('https://api.exchangerate-api.com/v4/latest/USD', timeout=10)
    response.raise_for_status()
    rate = float(response.json()['rates']['TWD'])
    if not 10 < rate < 100:
        raise ValueError(f'匯率異常：{rate}')
    return rate


def get_usd_to_twd_rate():
    return _try('USD', _fetch_rate)
