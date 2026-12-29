import pandas as pd
import pytest

import leek
import portfolio as pf
from market import Quote, Quotes


def trade(kind, day, price, quantity, **more):
    return {'Type': kind, 'Date': day, 'Price': price, 'Quantity': quantity, **more}


def quote(price, splits=()):
    days = pd.date_range('2024-01-01', '2024-12-31')
    return Quote(pd.Series(float(price), index=days), pd.Series({pd.Timestamp(day): factor for day, factor in splits}, dtype=float, index=pd.DatetimeIndex([day for day, _ in splits])))


def grow(portfolio, stocks, rate=30):
    leeks = leek.plant(portfolio)
    leek.update(leeks, pf.evaluate(portfolio, Quotes(stocks=stocks, rate=rate))[0])
    return leeks


A = {'Symbol': 'A', 'Name': '甲', 'Market': '美股', 'Transactions': [trade(pf.BUY, '2024-02-01', 10, 100, Plot=0), trade(pf.BUY, '2024-03-01', 20, 100, Plot=1),
                                                                 trade(pf.SELL, '2024-04-01', 30, 100, Plot=0)]}
B = {'Symbol': 'B', 'Name': '乙', 'Market': '台股', 'Transactions': [trade(pf.BUY, '2024-02-01', 50, 10, Plot=2)]}


def test_leek_exists_before_any_price():
    leeks = leek.plant([A, B])
    assert [(one.symbol, one.index, one.plot, one.left) for one in leeks] == [('A', 0, 0, 0), ('A', 1, 1, 100), ('A', 2, 0, 0), ('B', 0, 2, 10)]
    assert all(one.result is None and one.gain is None for one in leeks)


def test_results_go_into_the_right_leek():
    first, second, sale, other = grow([A, B], {'A': quote(25), 'B': quote(40)})
    assert first.sold and first.gain == pytest.approx((30 - 10) * 100 * 30)  # 賣完的看賣掉的價格
    assert not second.sold and second.gain == pytest.approx((25 - 20) * 100 * 30)
    assert sale.result.growth == pytest.approx(30 / 10 - 1) and sale.result.roots == (0,)  # 和割的那株自己的成本比
    assert other.gain == pytest.approx(-100)  # 台股不乘匯率


def test_missing_price_leaves_only_that_leek_alone():
    first, second, sale, other = grow([A, B], {'B': quote(60)})
    assert first.result is second.result is sale.result is None and second.left == 100
    assert other.gain == pytest.approx(100)


def test_no_new_price_keeps_the_last_result():
    leeks = grow([B], {'B': quote(60)})
    leek.update(leeks, [])
    assert leeks[0].gain == pytest.approx(100)


def test_split_changes_the_result_not_the_record():
    one = grow([B], {'B': quote(12.5, [('2024-06-01', 4.0)])})[0]
    assert (one.left, one.result.quantity, one.result.price) == (40, 40, 12.5)
    assert (one.trade['Quantity'], one.trade['Price']) == (10, 50)


def test_harvest_adds_up_real_gains_by_year():
    old = {**A, 'Transactions': [trade(pf.BUY, '2024-02-01', 10, 100, Plot=0), trade(pf.SELL, '2024-04-01', 30, 50, Plot=0), trade(pf.SELL, '2025-04-01', 5, 50, Plot=0)]}
    leeks = grow([old, B], {'A': quote(25), 'B': quote(40)})
    assert leek.harvest(leeks, 2025) == (1, pytest.approx(-5 * 50 * 30), 2, pytest.approx((20 - 5) * 50 * 30), 0)
    assert leek.harvest(leeks, 2026)[:2] == (0, 0)
    assert leek.harvest(leeks, 2025)[3] == pytest.approx(pf.evaluate([old], Quotes(stocks={'A': quote(25)}, rate=30))[0][0]['summary']['realized'] * 30)  # 和持股頁一樣
    assert leek.harvest(grow([old], {}), 2025) == (0, 0, 0, 0, 2)  # 沒有股價的另外說
