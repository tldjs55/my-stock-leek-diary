"""韭菜：一筆交易的容器。交易本身固定不變；股價帶來的結果由外面算好再更新進來，沒有新的結果就維持原樣。"""
from dataclasses import dataclass, field
from datetime import date

import portfolio as pf


@dataclass
class Leek:
    # 種下去就固定的
    symbol: str
    name: str
    market: str
    index: int  # 這檔股票的第幾筆交易
    trade: dict
    left: float  # 還剩幾股；沒有股價時照原始紀錄算
    # 之後才更新進來的
    result: pf.Result | None = None
    fx: float = 1
    plot: int | None = field(init=False)

    def __post_init__(self):
        self.plot = self.trade.get('Plot')

    def update(self, result, fx):
        self.result, self.fx, self.left = result, fx, result.left

    @property
    def is_sale(self):
        return self.trade['Type'] == pf.SELL

    @property
    def sold(self):
        return not self.left

    @property
    def day(self):
        return date.fromisoformat(self.trade['Date'])

    @property
    def note(self):
        return self.trade.get('Note') or ''

    @property
    def late_days(self):
        return (date.fromisoformat(self.trade.get('NoteDate', self.trade['Date'])) - self.day).days

    @property
    def currency(self):
        return 'US$' if self.market == '美股' else 'NT$'

    @property
    def gain(self):
        """賺賠多少台幣；還沒有股價時是 None。"""
        return self.result and self.result.growth * self.result.cost * self.fx


def plant(portfolio):
    """每筆交易一個容器，這時還不需要股價。"""
    return [Leek(stock['Symbol'], stock['Name'], stock['Market'], index, trade, left)
            for stock in portfolio
            for index, (trade, left) in enumerate(zip(stock['Transactions'], pf.match_sales(stock['Transactions'])[0]))]


def update(leeks, holdings):
    """把算好的結果放進對應的韭菜；拿不到股價的那幾檔不動。"""
    ready = {h['stock']['Symbol']: h for h in holdings}
    for leek in leeks:
        if h := ready.get(leek.symbol):
            leek.update(h['results'][leek.index], h['fx'])


def harvest(leeks, year):
    """收成的統計：(今年幾次, 今年實際賺賠, 歷年幾次, 歷年賺賠, 還沒有股價沒算到的次數)，金額是台幣，每株用自己的成本算。"""
    sales = [one for one in leeks if one.is_sale]
    known = [one for one in sales if one.result]
    recent = [one for one in known if one.day.year == year]
    return len(recent), sum(one.gain for one in recent), len(known), sum(one.gain for one in known), len(sales) - len(known)
