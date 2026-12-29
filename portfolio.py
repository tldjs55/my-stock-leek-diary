"""投資組合的檢查與計算邏輯（不依賴 Streamlit 與網路，方便測試）。"""
import json
import math
import re
from dataclasses import dataclass
from datetime import date as Date

import pandas as pd

BUY = '買入'
SELL = '賣出'
MAX_PRICE = 10_000_000
MAX_QUANTITY = 1_000_000_000
MAX_PLOT = 99_999

# 各市場對照的大盤 ETF：代號 -> Yahoo Finance 代號
BENCHMARKS = {
    '台股': ('0050', '0050.TW'),
    '美股': ('VOO', 'VOO'),
}


class PortfolioFileError(Exception):
    """投資組合檔案存在但無法使用。"""


def load_portfolio(path):
    """讀取 JSON 格式的示範資料。檔案不存在時回傳空清單；內容有問題時拋出例外，避免之後被空資料覆蓋。"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            portfolio = json.load(f)
    except FileNotFoundError:
        return []
    except (ValueError, RecursionError) as e:
        raise PortfolioFileError(f'無法解析檔案：{e}') from e
    except OSError as e:
        raise PortfolioFileError(f'無法開啟檔案：{e.strerror}') from e
    validate(portfolio)
    return place(portfolio)


def clean_symbol(text):
    """整理使用者輸入的代號；不合法時回傳 None。代號會組進查詢網址，因此只接受有限的字元。"""
    symbol = text.strip().upper().replace('.', '-')
    return symbol if re.fullmatch(r'[A-Z0-9][A-Z0-9-]{0,11}', symbol) else None


def _is_number(value, maximum):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and 0 < value <= maximum)


def _is_date(value):
    try:
        return isinstance(value, str) and Date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def validate(portfolio):
    """檢查每個欄位，指出第一個有問題的位置。"""
    if not isinstance(portfolio, list):
        raise PortfolioFileError('最外層應該是清單')
    seen = set()
    for number, stock in enumerate(portfolio, 1):
        where = f'第 {number} 檔股票'
        if not isinstance(stock, dict):
            raise PortfolioFileError(f'{where}格式不正確')
        symbol = stock.get('Symbol')
        if not isinstance(symbol, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,11}', symbol):
            raise PortfolioFileError(f'{where}的代號不正確')
        if symbol in seen:
            raise PortfolioFileError(f'{where}的代號重複')
        seen.add(symbol)
        if not isinstance(stock.get('Name'), str):
            raise PortfolioFileError(f'{where}的名稱不正確')
        if stock.get('Market') not in ('台股', '美股'):
            raise PortfolioFileError(f'{where}的市場不正確')
        if not isinstance(stock.get('Transactions'), list) or not stock['Transactions']:
            raise PortfolioFileError(f'{where}沒有交易')
        for index, t in enumerate(stock['Transactions'], 1):
            if not (isinstance(t, dict) and _is_date(t.get('Date')) and t.get('Type') in (BUY, SELL)
                    and _is_number(t.get('Price'), MAX_PRICE) and _is_number(t.get('Quantity'), MAX_QUANTITY)
                    and (t.get('Note') is None or isinstance(t['Note'], str))
                    and (t.get('Plot') is None or type(t['Plot']) is int and -MAX_PLOT - 1 <= t['Plot'] <= MAX_PLOT)
                    and (t.get('NoteDate') is None or _is_date(t['NoteDate']))):
                raise PortfolioFileError(f'{where}的第 {index} 筆交易不正確')


# 買入的 Plot 是種在哪一格；賣完後田裡留著根，拔掉才改成 -(格號 + 1)，格子空出來給別人種，也還查得到原本在哪。
# 賣出的 Plot 是割了哪一格的那株。

def place(portfolio):
    """讓田裡的每筆買入各占一格，直接改寫傳入的資料。已經有位置的不動；沒有的依日期補進最前面的空格。"""
    taken, homeless = set(), []
    for stock in portfolio:
        for t in stock['Transactions']:
            plot = t.get('Plot')
            if t['Type'] == SELL or plot is not None and plot < 0:
                continue
            if plot is None or plot in taken:
                homeless.append(t)
            else:
                taken.add(plot)
    plot = 0
    for t in sorted(homeless, key=lambda t: t['Date']):
        while plot in taken:
            plot += 1
        t['Plot'] = plot
        taken.add(plot)
    return portfolio


def match_sales(transactions):
    """回傳 (每筆買入還剩幾股, 每筆買入賣掉的總金額)，順序和傳入的一樣，賣出的位置都是 0。transactions 要先換算分割。"""
    return _cut(transactions)[:2]


def _cut(transactions):
    """每筆賣出割的是哪幾株：先割指定的那株，不夠再從最早買的開始。多回傳一份 {(賣出, 買入): 割了幾股}。"""
    pairs = {}
    left, proceeds = [0.0] * len(transactions), [0.0] * len(transactions)
    lots = []
    for index, t in sorted(enumerate(transactions), key=lambda pair: (pair[1]['Date'], pair[1]['Type'] == SELL)):
        if t['Type'] == BUY:
            left[index] = float(t['Quantity'])
            lots.append(index)
            continue
        plot, rest = t.get('Plot'), t['Quantity']

        def order(lot):
            where = transactions[lot].get('Plot')
            return 0 if plot is not None and where == -plot - 1 else 1 if plot is not None and where == plot else 2

        for lot in sorted(lots, key=order):
            taken = min(rest, left[lot])
            left[lot] -= taken
            if taken:
                pairs[index, lot] = taken
            proceeds[lot] += taken * t['Price']
            rest -= taken
    return [0.0 if n < 1e-6 else n for n in left], proceeds, pairs


def families(transactions):
    """哪些買賣要一起刪才乾淨：買入和割它的賣出算一家。順序和傳入的一樣；家裡還有沒賣完的，就是空的。"""
    left, _, pairs = _cut(transactions)
    home = list(range(len(transactions)))
    for sale, lot in pairs:
        old, new = home[sale], home[lot]
        home = [new if n == old else n for n in home]
    groups = [[n for n in range(len(home)) if home[n] == mine] for mine in home]
    return [[] if any(left[n] for n in group) else group for group in groups]


def price_step(price):
    """按一下加減多少：照台股的跳動單位，美股也用同一套，才不會按很久。"""
    return next((step for limit, step in ((10, 0.01), (50, 0.05), (100, 0.1), (500, 0.5), (1000, 1.0)) if price < limit), 5.0)


def pull(trade):
    """拔掉賣完留下的根，讓出格子。直接改寫傳入的資料。"""
    if trade.get('Plot') is not None and trade['Plot'] >= 0:
        trade['Plot'] = -trade['Plot'] - 1


def replant(transactions, left):
    """已經拔掉、但因為刪了賣出紀錄又有持股的，重新找位置。直接改寫傳入的資料，之後要再呼叫 place。"""
    for t, rest in zip(transactions, left):
        if t['Type'] == BUY and rest and t.get('Plot') is not None and t['Plot'] < 0:
            del t['Plot']


def in_date_order(transactions):
    """依日期排序；同一天視為先買後賣。"""
    return sorted(transactions, key=lambda t: (t['Date'], t['Type'] == SELL))


def has_oversell(transactions):
    """任何時間點的賣出股數是否超過當時持股。"""
    held = 0
    for t in in_date_order(transactions):
        held += t['Quantity'] if t['Type'] == BUY else -t['Quantity']
        if held < -1e-6:  # 分割換算後的股數可能有浮點誤差
            return True
    return False


def compare_with_benchmark(transactions, current_price, benchmark_close):
    """計算「同一天把同樣的錢拿去買大盤」的損益（皆為原幣別）。

    買入：以相同金額買進大盤，非交易日使用下一個交易日的收盤價；
          若之後尚無交易日，使用最近一個收盤價。
    賣出：賣掉持股的幾成，就同步賣掉幾成大盤。

    benchmark_close 是以日期為索引、由舊到新的收盤價。
    無法比較時（賣超、沒有買入、缺少價格）回傳 None。
    """
    if not transactions or benchmark_close.empty or has_oversell(transactions):
        return None

    dates = pd.DatetimeIndex(benchmark_close.index)
    # 大盤資料晚於第一筆交易太多時，比較結果沒有意義
    first_date = pd.Timestamp(min(t['Date'] for t in transactions))
    if dates[0] > first_date + pd.Timedelta(days=14):
        return None

    held = benchmark_held = 0.0
    cost = proceeds = benchmark_proceeds = 0.0
    for t in in_date_order(transactions):
        position = min(dates.searchsorted(pd.Timestamp(t['Date'])), len(dates) - 1)
        benchmark_price = float(benchmark_close.iloc[position])
        amount = t['Price'] * t['Quantity']
        if t['Type'] == BUY:
            held += t['Quantity']
            benchmark_held += amount / benchmark_price
            cost += amount
        else:
            sold = benchmark_held * t['Quantity'] / held
            held -= t['Quantity']
            benchmark_held -= sold
            proceeds += amount
            benchmark_proceeds += sold * benchmark_price

    return {
        'cost': cost,
        'profit': proceeds + held * current_price - cost,
        'benchmark_profit': benchmark_proceeds + benchmark_held * float(benchmark_close.iloc[-1]) - cost,
    }


def adjust_for_splits(transactions, close, splits):
    """把分割前的價格與股數換算成現在的基準。

    close 是已還原所有分割的收盤價。每次都用最新的分割紀錄重算，不改寫存檔，因此未來再分割也適用。
    使用者可能在某次分割後手動改過記錄，所以比對成交價與行情，找出還有哪幾次分割沒換算。
    """
    splits = splits.sort_index()
    adjusted = []
    for t in transactions:
        later = [float(f) for f in splits[splits.index > pd.Timestamp(t['Date'])]]
        market_price = price_on(close, t['Date'])
        if later and market_price:
            # 依序代表：全部未換算、已換算第 1 次、已換算前 2 次……全部換算完
            factors = [math.prod(later[i:]) for i in range(len(later) + 1)]
            distances = [abs(math.log(t['Price'] / market_price / f)) for f in factors]
            # 與「未換算」相差兩成以內視為當日波動；配股等小比例調整也因此一律換算
            best = 0 if distances[0] < math.log(1.2) else distances.index(min(distances))
            if factors[best] != 1:
                t = {**t, 'Price': t['Price'] / factors[best], 'Quantity': t['Quantity'] * factors[best]}
        adjusted.append(t)
    return adjusted


def has_unapplied_split(close, splits):
    """資料源已列出分割、股價卻還沒還原時，分割日會出現與比例相當的跳空。"""
    for day, factor in splits.items():
        position = close.index.searchsorted(day)
        # 小比例調整和一般漲跌無法區分，不檢查
        if 0 < position < len(close) and abs(math.log(factor)) > math.log(1.5):
            gap = math.log(close.iloc[position - 1] / close.iloc[position])
            if abs(gap - math.log(factor)) < abs(gap):
                return True
    return False


def traded_price_on(close, splits, date):
    """當天實際看到的收盤價，也就是把已還原的價格換回分割前。"""
    price = price_on(close, date)
    return price and price * float(splits[splits.index > pd.Timestamp(date)].prod())


def price_on(close, date):
    """當天或下一個交易日的收盤價；之後還沒有交易日則回傳 None。"""
    position = close.index.searchsorted(pd.Timestamp(date))
    return float(close.iloc[position]) if position < len(close) else None


def summarize(transactions, current_price):
    """單一股票的持股、成本與損益（原幣別，平均成本法）。"""
    buys = [t for t in transactions if t['Type'] == BUY]
    sells = [t for t in transactions if t['Type'] == SELL]
    bought = sum(t['Quantity'] for t in buys)
    sold = sum(t['Quantity'] for t in sells)
    invested = sum(t['Price'] * t['Quantity'] for t in buys)
    proceeds = sum(t['Price'] * t['Quantity'] for t in sells)
    average_cost = invested / bought if bought else 0
    held = bought - sold
    return {
        'held': held,
        'average_cost': average_cost,
        'invested': invested,
        'holding_cost': average_cost * held,
        'value': current_price * held,
        'unrealized': (current_price - average_cost) * held,
        'realized': proceeds - average_cost * sold,
    }


@dataclass(frozen=True)
class Result:
    """一筆交易到現在的結果（原幣別，分割已換算）。"""
    left: float  # 還剩幾股
    growth: float  # 賺賠幾成，也是韭菜的高度：還在的看現價，賣掉的看賣掉的價格，都和這株自己的成本比
    cost: float  # growth 對應的成本
    price: float  # 換算後的成交價
    quantity: float  # 換算後的股數
    family: tuple = ()  # 要整株刪掉時，得一起刪的是第幾筆；還沒賣完就是空的
    roots: tuple = ()  # 賣出才有：割的是第幾筆買入


def results(trades, current_price):
    """每筆交易各自的結果，順序和傳入的一樣。trades 要先換算分割。"""
    left, proceeds, pairs = _cut(trades)
    found = []
    for index, (t, rest, got, family) in enumerate(zip(trades, left, proceeds, families(trades))):
        price, quantity, roots = t['Price'], t['Quantity'], {}
        if t['Type'] == SELL:
            roots = {lot: taken for (sale, lot), taken in pairs.items() if sale == index}
            unit_cost = sum(trades[lot]['Price'] * taken for lot, taken in roots.items()) / sum(roots.values()) if roots else price
            growth = price / unit_cost - 1
        else:
            unit_cost, growth = price, (current_price if rest else got / quantity) / price - 1
        found.append(Result(rest, growth, unit_cost * (rest or quantity), price, quantity, tuple(family), tuple(sorted(roots))))
    return found


def evaluate(portfolio, quotes):
    """用抓好的行情算出每檔的損益。回傳 (持股, 無法和大盤比較的股票)；沒有行情的那幾檔不列入。"""
    holdings, odd = [], []
    for stock in portfolio:
        quote = quotes.stocks.get(stock['Symbol'])
        if not quote:
            continue
        trades = adjust_for_splits(stock['Transactions'], quote.close, quote.splits)
        benchmark = quotes.benchmarks.get(stock['Market'])
        comparison = compare_with_benchmark(trades, quote.price, benchmark) if benchmark is not None else None
        if benchmark is not None and comparison is None:
            odd.append(stock)
        holdings.append({'stock': stock, 'trades': trades, 'close': quote.close, 'price': quote.price,
                         'fx': quotes.rate if stock['Market'] == '美股' else 1, 'summary': summarize(trades, quote.price),
                         'comparison': comparison, 'results': results(trades, quote.price)})
    return holdings, odd
