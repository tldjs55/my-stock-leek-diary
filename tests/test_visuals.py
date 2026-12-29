import re

import pytest

import portfolio as pf
import visuals as ui
from leek import Leek

def leek(kind=pf.BUY, **changes):
    trade = {'Type': kind, 'Date': '2024-01-04', 'Price': 10, 'Quantity': 1000, 'Note': '<img src=x onerror=alert(1)>'}
    one = Leek('A', '<b>名稱</b>', '台股', 0, trade, 1000)
    one.update(pf.Result(**{'left': 1000, 'growth': .3, 'cost': 10000, 'price': 10, 'quantity': 1000} | changes), 1)
    return one


def test_user_text_is_escaped():
    html = ui.trade_card(leek()) + ui.holding_row('A', leek().name, 1, 1, 0, 0) + ui.holding_card('A', leek().name, {'held': 1, 'average_cost': 1}, 1, 'NT$')
    assert '<b>名稱' not in html and html.count('&lt;b&gt;名稱') == 3


@pytest.mark.parametrize('changes, text', [
    ({}, '目前賺 NT$3,000'),
    ({'growth': -.2}, '目前賠 NT$2,000'),
    ({'left': 0}, '賣掉賺 NT$3,000'),
])
def test_card_tells_the_outcome_in_money(changes, text):
    assert text in ui.trade_card(leek(**changes))


@pytest.mark.parametrize('mine, market, bars', [
    (50, 100, [('0.0', '50.0'), ('0.0', '100.0')]),
    (-50, 50, [('0.0', '50.0'), ('50.0', '50.0')]),     # 虧損畫在零的左邊
    (-100, -50, [('0.0', '100.0'), ('50.0', '50.0')]),
    (0, 0, [('0.0', '0.0'), ('0.0', '0.0')]),
])
def test_race_bars_share_one_scale(mine, market, bars):
    html = ui.versus([('你', '', mine, 0), ('大盤', '', market, 0)])
    assert re.findall(r'left:([\d.]+)%;width:([\d.]+)%', html) == bars


def test_card_shows_what_is_left_after_a_partial_sale():
    assert '還剩' not in ui.trade_card(leek())
    assert '還剩 1 股' in ui.trade_card(leek(left=1))


def test_harvest_shows_only_what_the_leek_earned():
    root, cut = leek(), leek(pf.SELL, left=0, growth=.5, cost=5000, price=15, quantity=500)
    text = ui.harvest_card(cut, [root]) + ui.harvest_row(cut)
    assert '賺 NT$2,500' in text and '+<i>NT$</i>2,500' in text and 'NT$10.00 → NT$15.00' in text
    assert '買' not in text and '賣' not in text and '<b>名稱' not in text
    assert ui.harvest_words(cut, [root]).count('「') == 2
