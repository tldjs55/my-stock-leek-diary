import pandas as pd
import pytest

import portfolio as pf


def tx(date, kind, price, quantity):
    return {'Date': date, 'Type': kind, 'Price': price, 'Quantity': quantity}


@pytest.fixture
def close():
    # 1/6、1/7 是週末，沒有資料
    return pd.Series(
        [100.0, 110.0, 125.0, 150.0],
        index=pd.to_datetime(['2024-01-04', '2024-01-05', '2024-01-08', '2024-01-09']),
    )


def test_missing_file_is_empty(tmp_path):
    assert pf.load_portfolio(tmp_path / 'none.json') == []


@pytest.mark.parametrize('content', ['{broken', '{}', '[{"Symbol": "2330"}]'])
def test_bad_file_raises_and_is_untouched(tmp_path, content):
    path = tmp_path / 'p.json'
    path.write_text(content, encoding='utf-8')
    with pytest.raises(pf.PortfolioFileError):
        pf.load_portfolio(path)
    assert path.read_text(encoding='utf-8') == content


def test_oversell():
    buy = tx('2024-01-05', pf.BUY, 10, 10)
    assert not pf.has_oversell([buy, tx('2024-01-08', pf.SELL, 10, 10)])
    assert pf.has_oversell([buy, tx('2024-01-08', pf.SELL, 10, 11)])
    # 總數足夠，但賣出早於買入
    assert pf.has_oversell([buy, tx('2024-01-04', pf.SELL, 10, 5)])
    # 同一天先買後賣，與輸入順序無關
    assert not pf.has_oversell([tx('2024-01-05', pf.SELL, 10, 10), buy])


def test_benchmark_buy_and_hold(close):
    result = pf.compare_with_benchmark([tx('2024-01-04', pf.BUY, 50, 20)], 60, close)
    assert result == pytest.approx({'cost': 1000, 'profit': 200, 'benchmark_profit': 500})


def test_benchmark_weekend_uses_next_trading_day(close):
    result = pf.compare_with_benchmark([tx('2024-01-06', pf.BUY, 125, 10)], 125, close)
    assert result['benchmark_profit'] == pytest.approx(250)


def test_benchmark_sells_same_fraction(close):
    trades = [tx('2024-01-04', pf.BUY, 50, 20), tx('2024-01-08', pf.SELL, 70, 10)]
    result = pf.compare_with_benchmark(trades, 60, close)
    # 自己：賣 700 + 剩 600 - 1000；大盤：賣 5 股 @125 + 剩 5 股 @150 - 1000
    assert result == pytest.approx({'cost': 1000, 'profit': 300, 'benchmark_profit': 375})


def test_benchmark_not_comparable(close):
    assert pf.compare_with_benchmark([], 60, close) is None
    assert pf.compare_with_benchmark([tx('2024-01-04', pf.SELL, 50, 1)], 60, close) is None
    assert pf.compare_with_benchmark([tx('2020-01-02', pf.BUY, 50, 1)], 60, close) is None
    assert pf.compare_with_benchmark([tx('2024-01-04', pf.BUY, 50, 1)], 60, close[:0]) is None


def test_split_adjusts_only_raw_trades(close):
    splits = pd.Series([4.0], index=pd.to_datetime(['2024-01-08']))
    raw, manual, after = pf.adjust_for_splits([
        tx('2024-01-04', pf.BUY, 404, 10), tx('2024-01-04', pf.BUY, 101, 40),
        tx('2024-01-08', pf.BUY, 125, 5)], close, splits)
    assert (raw['Price'], raw['Quantity']) == (101, 40)
    assert (manual['Price'], manual['Quantity']) == (101, 40)
    assert (after['Price'], after['Quantity']) == (125, 5)


def test_summarize():
    s = pf.summarize([tx('2024-01-04', pf.BUY, 50, 20), tx('2024-01-08', pf.SELL, 70, 10)], 60)
    assert s == {'held': 10, 'average_cost': 50, 'invested': 1000, 'holding_cost': 500,
                 'value': 600, 'unrealized': 100, 'realized': 200}


def stock(**changes):
    return [{'Symbol': '2330', 'Name': '台積電', 'Market': '台股',
             'Transactions': [tx('2024-01-04', pf.BUY, 10, 1) | changes]}]


@pytest.mark.parametrize('changes', [
    {'Date': '2025/13/40'}, {'Date': None}, {'Type': 'x'}, {'Price': 'abc'}, {'Price': 0},
    {'Price': float('nan')}, {'Price': float('inf')}, {'Quantity': -5}, {'Quantity': True},
    {'Quantity': 10 ** 12}, {'Note': 5}, {'NoteDate': 'x'}])
def test_validate_rejects_bad_transactions(changes):
    pf.validate(stock())
    with pytest.raises(pf.PortfolioFileError):
        pf.validate(stock(**changes))


@pytest.mark.parametrize('changes', [
    {'Symbol': '../x'}, {'Symbol': ''}, {'Market': '港股'}, {'Name': None}, {'Transactions': []}])
def test_validate_rejects_bad_stocks(changes):
    with pytest.raises(pf.PortfolioFileError):
        pf.validate([stock()[0] | changes])


def test_validate_rejects_duplicates():
    with pytest.raises(pf.PortfolioFileError):
        pf.validate(stock() + stock())


def test_clean_symbol():
    assert [pf.clean_symbol(s) for s in (' brk.b ', '00878', 'AAPL')] == ['BRK-B', '00878', 'AAPL']
    assert all(pf.clean_symbol(s) is None for s in (' ', '', '../../x', 'A?b=1', 'A/B', 'A' * 13, '台積電'))


def test_traded_price_round_trips_through_split_adjustment(close):
    splits = pd.Series([4.0], index=pd.to_datetime(['2024-01-08']))
    price = pf.traded_price_on(close, splits, '2024-01-04')
    assert price == 400
    assert pf.adjust_for_splits([tx('2024-01-04', pf.BUY, price, 10)], close, splits)[0]['Quantity'] == 40


def test_small_stock_dividend_always_adjusts(close):
    splits = pd.Series([1.05], index=pd.to_datetime(['2024-01-08']))
    assert pf.adjust_for_splits([tx('2024-01-04', pf.BUY, 101, 100)], close, splits)[0]['Quantity'] == 105


def test_multiple_splits_with_partial_manual_adjustment(close):
    splits = pd.Series([4.0, 10.0], index=pd.to_datetime(['2024-01-05', '2024-01-08']))
    trades = [tx('2024-01-04', pf.BUY, 4000, 1),   # 原始記錄
              tx('2024-01-04', pf.BUY, 1000, 4),   # 第一次分割後手動改過
              tx('2024-01-04', pf.BUY, 100, 40)]   # 兩次都改過
    for t in pf.adjust_for_splits(trades, close, splits):
        assert (t['Price'], t['Quantity']) == (100, 40)


@pytest.mark.parametrize('factor', [4.0, 0.1])
def test_future_split_of_holding_and_benchmark_keeps_result(close, factor):
    """今天的結果，不應因為明天持股或大盤分割（或合併）而改變。"""
    trades = [tx('2024-01-04', pf.BUY, 100, 200), tx('2024-01-08', pf.SELL, 125, 100)]
    before = pf.compare_with_benchmark(trades, 150, close)
    after_close = pd.concat([close, pd.Series([150.0], index=pd.to_datetime(['2024-01-10']))]) / factor
    splits = pd.Series([factor], index=pd.to_datetime(['2024-01-10']))
    adjusted = pf.adjust_for_splits(trades, after_close, splits)
    assert pf.compare_with_benchmark(adjusted, 150 / factor, after_close) == pytest.approx(before)
    # 分割後才賣，股數以新的為準
    assert not pf.has_oversell(adjusted + [tx('2024-01-10', pf.SELL, 1, 100 * factor)])
    assert pf.has_oversell(adjusted + [tx('2024-01-10', pf.SELL, 1, 100 * factor + 1)])


def test_unapplied_split_is_detected(close):
    splits = pd.Series([4.0], index=pd.to_datetime(['2024-01-08']))
    assert not pf.has_unapplied_split(close, splits)
    raw = close.copy()
    raw.iloc[:2] *= 4
    assert pf.has_unapplied_split(raw, splits)


def buy(date, **more):
    return {'Date': date, 'Type': pf.BUY, 'Price': 1, 'Quantity': 1} | more


def test_place_fills_free_plots_in_date_order():
    data = [{'Transactions': [buy('2024-03-01'), buy('2024-01-01', Plot=1), {**buy('2024-04-01'), 'Type': pf.SELL}]},
            {'Transactions': [buy('2024-02-01'), buy('2024-05-01', Plot=1)]}]  # 重複的位置也會重新安排
    pf.place(data)
    assert [t.get('Plot') for s in data for t in s['Transactions']] == [2, 1, None, 0, 3]
    again = [dict(t) for s in data for t in s['Transactions']]
    pf.place(data)
    assert [t for s in data for t in s['Transactions']] == again


def test_sale_cuts_the_chosen_plot_then_the_oldest():
    trades = [buy('2024-01-01', Plot=0), buy('2024-02-01', Plot=1), buy('2024-03-01', Plot=2)]
    q = trades[0]['Quantity']
    sale = {'Date': '2024-04-01', 'Type': pf.SELL, 'Price': 20, 'Quantity': q, 'Plot': 1}
    assert pf.match_sales(trades + [sale])[0] == [q, 0, q, 0]
    assert pf.match_sales(trades + [{**sale, 'Quantity': q * 1.5}])[0] == [q / 2, 0, q, 0]
    assert pf.match_sales(trades + [{**sale, 'Plot': None}])[0] == [0, q, q, 0]
    assert pf.match_sales(trades + [sale])[1] == [0, q * 20, 0, 0]
    # 賣出日還沒買的那株不會被割
    assert pf.match_sales(trades + [{**sale, 'Date': '2024-01-15'}])[0] == [0, q, q, 0]


def test_pulled_root_frees_the_plot_and_is_remembered():
    trades = [buy('2024-01-01', Plot=0), buy('2024-02-01', Plot=1)]
    q = trades[0]['Quantity']
    trades.append({'Date': '2024-04-01', 'Type': pf.SELL, 'Price': 20, 'Quantity': q, 'Plot': 1})
    pf.pull(trades[1])
    pf.pull(trades[1])  # 拔兩次也一樣
    assert [t['Plot'] for t in trades] == [0, -2, 1]
    trades.append(buy('2024-05-01'))  # 新的種進空出來的格子，舊的賣出不會算到它
    pf.place([{'Transactions': trades}])
    assert trades[3]['Plot'] == 1
    assert pf.match_sales(trades)[0] == [q, 0, 0, q]
    trades = [trades[0], trades[1], trades[3]]  # 刪掉賣出：舊的那株回來，找新的空格
    pf.replant(trades, pf.match_sales(trades)[0])
    pf.place([{'Transactions': trades}])
    assert [t['Plot'] for t in trades] == [0, 2, 1]


def test_price_step_follows_the_price():
    assert [pf.price_step(p) for p in (5, 36.4, 90.85, 255, 815, 2160)] == [0.01, 0.05, 0.1, 0.5, 1.0, 5.0]


def test_whole_leek_is_removed_with_the_sales_that_cut_it():
    def trade(kind, day, plot):
        return {'Type': kind, 'Date': f'2024-01-{day:02}', 'Price': 10, 'Quantity': 100, 'Plot': plot}
    trades = [trade(pf.BUY, 1, 0), trade(pf.BUY, 2, 1), trade(pf.SELL, 3, 1), trade(pf.BUY, 4, 2), {**trade(pf.SELL, 5, 2), 'Quantity': 40}]
    assert pf.families(trades) == [[], [1, 2], [1, 2], [], []]  # 還有持股的不能整株刪
    rest = [t for n, t in enumerate(trades) if n not in (1, 2)]
    assert pf.match_sales(rest)[0] == [100, 60, 0]  # 刪掉後不影響別株
    both = [trade(pf.BUY, 1, 0), trade(pf.BUY, 2, 1), {**trade(pf.SELL, 3, 0), 'Quantity': 200}]
    assert pf.families(both) == [[0, 1, 2]] * 3  # 一次賣掉兩株的，三筆是一家
