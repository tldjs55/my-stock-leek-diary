import copy
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st

import leek
import market
import portfolio as pf
import storage
import visuals as ui

FOLDER = Path(__file__).parent
DATABASE = Path(os.environ.get('LEEK_DATA', FOLDER)) / 'my_portfolio.db'  # 打包版放在使用者自己的資料夾
SAMPLE_FILE = FOLDER / 'sample_portfolio.json'
CHECK_SECONDS = 60  # 多久檢查一次股價有沒有變

st.set_page_config(page_title='我的韭菜日記', page_icon='🌱', layout='wide')
st.html(ui.CSS)
ART = {file.name.split('.')[0]: json.loads(file.read_text(encoding='utf-8')) for file in (FOLDER / 'art').glob('*.pixelspec.json')}
farm = st.components.v2.component('farm', html=ui.FARM, isolate_styles=False,
                                  js=f'const ART = {json.dumps(ART)}\n' + ''.join((FOLDER / name).read_text(encoding='utf-8') for name in ('sprites.js', 'farm.js')))
form_keys = st.components.v2.component('form_keys', html=ui.FORM_KEYS, js=(FOLDER / 'form.js').read_text(encoding='utf-8'), isolate_styles=False)


# ---------- 資料 ----------

def is_demo():
    return st.query_params.get('demo') == '1'


def load():
    if is_demo():
        # 示範模式的修改只留在這次連線，不寫入檔案
        if 'demo' not in st.session_state:
            st.session_state.demo = pf.load_portfolio(SAMPLE_FILE)
        return copy.deepcopy(st.session_state.demo)
    return storage.load(DATABASE)


def plain(text):
    """跳脫 Markdown，避免筆記內容變成連結、外部圖片或數學式。"""
    return re.sub(r'([\\`*_{}\[\]()#+\-.!|~$<>:&])', r'\\\1', str(text))


def save_and_refresh(original, portfolio, message, show=None, cut=False):
    """original 是開啟對話框時的內容；若資料已在別處變更就不覆蓋。show 是存好後要在日記走過去看的那一格，cut 表示那一株剛被割。"""
    portfolio = [stock for stock in portfolio if stock['Transactions']]
    try:
        if is_demo():
            pf.validate(portfolio)
            st.session_state.demo = portfolio
        else:
            storage.save(DATABASE, original, portfolio)
    except storage.ConflictError:
        st.error('資料已在其他分頁變更，這次沒有儲存。請重新整理後再試。')
        return
    except pf.PortfolioFileError as e:
        st.error(f'沒有儲存成功：{plain(e)}')
        return
    st.session_state.message = message
    if show is not None:  # 剛記下的交易：翻到日記，看它種下或被割
        st.session_state.show = {'key': str(show), 'cut': cut, 'id': uuid4().hex}
    st.rerun()


def adjusted(symbol, stock_market, transactions):
    """換算分割後的交易；拿不到行情時維持原樣。"""
    try:
        quote = market.quote(symbol, stock_market, transactions)
        return pf.adjust_for_splits(transactions, quote.close, quote.splits)
    except Exception:
        return transactions


def settle(portfolio):
    """存檔前整理田地：還沒有位置的補進空格。"""
    for stock in portfolio:
        trades = stock['Transactions']
        if not trades:
            continue
        try:
            quote = market.quote(stock['Symbol'], stock['Market'], trades)
        except Exception:
            continue  # 不確定有沒有分割過，先不動
        pf.replant(trades, pf.match_sales(pf.adjust_for_splits(trades, quote.close, quote.splits))[0])
    pf.place(portfolio)


def show_problems(portfolio, quotes, odd):
    for key, error in quotes.failed.items():
        if key == 'USD':
            st.warning(f'無法取得匯率，美股暫以 1 美元 = {market.FALLBACK_RATE} 台幣換算，金額僅供參考。')
        elif key in pf.BENCHMARKS:
            st.warning(f'無法取得 {pf.BENCHMARKS[key][0]} 的行情，{key}暫時不能和大盤比較。（{plain(error)}）')
        else:
            name = next(s['Name'] for s in portfolio if s['Symbol'] == key)
            st.warning(f'無法取得 {plain(name)}（{key}）的行情，田裡先維持原樣，也不列入損益。（{plain(error)}）')
    for stock in odd:
        st.warning(f"{plain(stock['Name'])}（{stock['Symbol']}）的交易記錄無法和大盤比較，請檢查是否有賣超。")


# ---------- 對話框 ----------

def note_input(key, current=''):
    return st.text_input('給未來的自己一句話', value=current, max_chars=140, key=f'note-{key}',
                         placeholder='現在心裡在想什麼？').strip()


def with_note(transaction, note):
    """寫入想法；清空就移除，內容有變才更新寫下的日期。"""
    if note == transaction.get('Note', ''):
        return transaction
    result = {k: v for k, v in transaction.items() if k not in ('Note', 'NoteDate')}
    return result | {'Note': note, 'NoteDate': date.today().isoformat()} if note else result


def show_past_note(selling):
    """賣出前，先看看這一株當初買進時寫的話。"""
    if selling.note:
        st.info(f'{selling.trade["Date"]} 買進時你寫下：「{plain(selling.note)}」這個理由還在嗎？')


def stop_editing():
    """取消表單後，股價要繼續更新；取消只會重畫日記那一塊，不會經過 main。"""
    st.session_state.editing = False


def write_dialog(portfolio, selling=None, plot=None):
    """空地只能種（買入），有韭菜的地方只能收割（賣出）。selling 是要賣的那一株；plot 是要種在哪一格，沒有指定就種在最前面的空格。"""
    # 每次打開都用新的 form，欄位才不會留著上一筆填的內容
    st.dialog('割韭菜' if selling else '種韭菜', width='medium', on_dismiss=stop_editing)(write_form)(uuid4().hex, portfolio, selling, plot)


def pick_stock(form, portfolio):
    """選股票的欄位。回傳 (代號, 市場, 名稱, 持有的那一檔)；還沒選好時代號是 None。"""
    known = {f"{s['Symbol']} {s['Name']}": s for s in portfolio}
    choice = st.selectbox('哪一檔？', list(known), index=None, accept_new_options=True,
                          placeholder='選擇持股，或輸入新代號，例如 2330、AAPL', key=f'stock-{form}')
    nothing = None, None, '', None
    if not choice:
        return nothing
    symbol = known[choice]['Symbol'] if choice in known else pf.clean_symbol(choice)
    if not symbol:
        st.error('代號只能包含英文、數字、「.」和「-」，最多 12 個字。')
        return nothing
    stock = next((s for s in portfolio if s['Symbol'] == symbol), None)
    if stock:
        return symbol, stock['Market'], stock['Name'], stock
    try:
        with st.spinner('查詢中'):
            found, stock_market = market.find_stock(symbol)
    except Exception:
        st.error(f'找不到 {symbol}。請確認代號，或稍後再試。')
        return nothing
    name = st.text_input(f'名稱（{stock_market}）', value=found[:60], max_chars=60, key=f'name-{form}-{symbol}')
    return symbol, stock_market, name, None


def closing_price(symbol, stock_market, day):
    """當天收盤價，用來先幫忙填價格；查不到就是 None。"""
    try:
        quote = market.quote(symbol, stock_market, [{'Date': day.isoformat()}])
        price = round(pf.traded_price_on(quote.close, quote.splits, day) or quote.price, 2)
        return price if 0.01 <= price <= pf.MAX_PRICE else None
    except Exception:
        return None


def write_form(form, original, selling, plot):
    st.session_state.editing = True
    keys = st.container()
    portfolio = copy.deepcopy(original)
    with st.container():  # 查詢中、找不到這些訊息都放在這裡，下面的欄位才不會跟著重畫
        if selling:
            stock = next(s for s in portfolio if s['Symbol'] == selling.symbol)
            symbol, stock_market, name = stock['Symbol'], stock['Market'], stock['Name']
            bought = selling.day
            st.write(f'**{plain(symbol)}** {plain(name)}，{bought.year}/{bought.month}/{bought.day} 買的這株，還有 {selling.left:,.0f} 股。')
        else:
            symbol, stock_market, name, stock = pick_stock(form, portfolio)
    kind = pf.SELL if selling else pf.BUY
    left, middle, right = st.columns(3)
    day = left.date_input('日期', value=date.today(), min_value=selling.day if selling else date(1990, 1, 1), max_value=date.today(), key=f'day-{form}')
    # 查價要連網路，欄位不等它：畫好後瀏覽器才通知要查哪一天。這裡只告訴瀏覽器查到多少，價格欄只由瀏覽器填，
    # 兩邊都去寫同一格的話，晚到的就會蓋掉對方。about 要寫明是哪一張表單，不然剛打開時會把上一張的結果當成自己的。
    about, found = f'{form} {symbol} {day}' if symbol else '', st.session_state.setdefault(f'closing-{form}', {})
    if about and about not in found and (st.session_state.get('keys-write') or {}).get('look') == about:
        found[about] = closing_price(symbol, stock_market, day)
    looking, closing = bool(about) and about not in found, found.get(about)
    with keys:
        form_keys(key='keys-write', data={'typing': False, 'about': about, 'looking': looking, 'price': closing}, on_look_change=lambda: None)
    price = middle.number_input('收割價（每股）' if kind == pf.SELL else '成本價（每股）', min_value=0.01, max_value=float(pf.MAX_PRICE), value=None, format='%.2f', placeholder='查詢中' if looking else None,
                                step=pf.price_step(closing or 1), key=f'price-{form}')
    owned = max(1, int(selling.left)) if selling else None  # 賣出先帶入這株全部的股數
    quantity = right.number_input('股數', min_value=1, max_value=pf.MAX_QUANTITY, value=owned, step=1000 if owned and stock_market == '台股' and owned % 1000 == 0 else 1, key=f'quantity-{form}')
    hint = '1 張 = 1000 股。' if kind == pf.BUY and stock_market == '台股' else ''
    st.caption('價格先帶入當天收盤價，請改成你自己的成交價。' + hint)
    note = note_input(f'new-{form}-{kind}')
    if selling:
        show_past_note(selling)

    if st.button('記下來', type='primary', width='stretch'):
        missing = [label for label, value in (('股票', symbol), ('名稱', name.strip() or not symbol), ('價格', price), ('股數', quantity)) if not value]
        if missing:
            st.session_state[f'early-{form}'] = missing == ['價格'] and (looking or closing)  # 太早按了，價格馬上會填進來
            st.error(f"還沒填{'、'.join(missing)}。")
            return
        trade = with_note({'Date': day.isoformat(), 'Type': kind, 'Price': price, 'Quantity': quantity}, note)
        if kind == pf.BUY and plot is not None:
            trade['Plot'] = plot
        elif selling:
            trade['Plot'] = selling.plot
        trades = (stock['Transactions'] if stock else []) + [trade]
        if kind == pf.SELL and pf.has_oversell(adjusted(symbol, stock_market, trades)):
            st.error('割的股數超過當時的持股。請檢查股數與日期。')
            return
        if kind == pf.SELL:
            before, after = (pf.match_sales(adjusted(symbol, stock_market, each))[0] for each in (trades[:-1], trades))
            cut = [n for n, rest in enumerate(before) if after[n] < rest]
            if cut != [selling.index]:  # 對著這株賣，就不能動到別株
                st.error(f'割的股數超過這株的持股，這株還有 {selling.left:,.0f} 股。')
                return
        if stock:
            stock['Transactions'] = trades
        else:
            portfolio.append({'Symbol': symbol, 'Name': name.strip(), 'Market': stock_market, 'Transactions': trades})
        settle(portfolio)
        save_and_refresh(original, portfolio, f'{"割下" if selling else "種下"} {plain(name)} {quantity:,} 股',
                         show=trade['Plot'], cut=kind == pf.SELL)
    elif not looking and st.session_state.get(f'early-{form}'):  # 還沒看過的價格不能直接存
        st.info('收盤價填好了，看過沒問題再按一次「記下來」。' if price else '查不到收盤價，請自己填成交價。')


@st.dialog('編輯日記', on_dismiss=stop_editing)
def edit_dialog(original, chosen):
    st.session_state.editing = True
    form_keys(key='keys-edit', data={'typing': True})  # 就是要改這句話，直接開始輸入
    portfolio = copy.deepcopy(original)
    stock = next(s for s in portfolio if s['Symbol'] == chosen.symbol)
    index = chosen.index
    trade = stock['Transactions'][index]
    st.write(f"{trade['Date']} {'收成' if chosen.is_sale else '買入'} {plain(stock['Name'])} {trade['Quantity']:,} 股")
    note = note_input(f"edit-{stock['Symbol']}-{index}", trade.get('Note', ''))
    if st.button('儲存', type='primary', width='stretch'):
        stock['Transactions'][index] = with_note(trade, note)
        save_and_refresh(original, portfolio, '已更新日記')
    if chosen.is_sale:
        return  # 收成箱的清單裡就能刪
    with st.expander('刪除這筆交易'):
        st.write('交易和日記會一起刪除，無法復原。')
        if st.button('確定刪除'):
            rest = stock['Transactions'][:index] + stock['Transactions'][index + 1:]
            if pf.has_oversell(adjusted(stock['Symbol'], stock['Market'], rest)):
                st.error('這株已經收成過，不能只刪掉買入。請到收成箱整株刪除。')
                return
            stock['Transactions'] = rest
            settle(portfolio)
            save_and_refresh(original, portfolio, '已刪除交易')


# ---------- 頁面 ----------

def assets_section(holdings):
    """現在有多少錢在股票裡。"""
    total = {k: sum(h['summary'][k] * h['fx'] for h in holdings)
             for k in ('value', 'invested', 'holding_cost', 'unrealized', 'realized')}
    sold_cost = total['invested'] - total['holding_cost']
    st.html(ui.today_panel(
        date.today(), f"目前市值 <span>{ui.money(total['value'])}</span>", f"成本 {ui.money(total['holding_cost'])}", [
            ('未實現損益', total['unrealized'], True,
             f"{total['unrealized'] / total['holding_cost']:+.1%}" if total['holding_cost'] > 0.01 else '目前沒有持股'),
            ('已實現損益', total['realized'], True,
             f"{total['realized'] / sold_cost:+.1%}" if sold_cost > 0.01 else '還沒有賣出'),
        ]))


def select(state, key):
    st.session_state[state] = key


@st.fragment(run_every=CHECK_SECONDS)
def watch_prices(portfolio, prices):
    """股價有變，或原本拿不到的回來了，就重新整理畫面；對話框開著時不打擾。"""
    if not st.session_state.get('editing') and prices | market.fetch(portfolio).prices != prices:
        st.rerun()


def mark_of(one):
    """刪除前核對是不是同一筆：刪掉一筆後，後面的編號會往前移。"""
    return f"{one.trade['Type']} {one.trade['Date']} {one.trade['Price']} {one.trade['Quantity']}"


def removals(one):
    """收成箱裡的這一株可以怎麼處理：[動作, 選項上的字]；還有一部分在田裡的不能整株刪。拿不到股價時不知道有沒有分割過，先不給刪。"""
    if not one.result or not one.is_sale:
        return []
    return ([['drop', '整株刪除']] if one.result.family else []) + [['undo', '放回田裡，當作沒割過']]


def remove(original, chosen, how):
    portfolio = copy.deepcopy(original)
    stock = next(s for s in portfolio if s['Symbol'] == chosen.symbol)
    gone = chosen.result.family if how == 'drop' else [chosen.index]
    stock['Transactions'] = [t for n, t in enumerate(stock['Transactions']) if n not in gone]
    settle(portfolio)
    save_and_refresh(original, portfolio, '已刪除' if how == 'drop' else '已放回田裡')


@st.fragment
def diary_page(portfolio, leeks):
    """過去：每一筆交易當時怎麼想，後來對不對。買入是田裡的一株，賣完留下根，拔掉就空出來；每次收成都放進收成箱。"""
    by_trade = {(one.symbol, one.index): one for one in leeks}
    used = {one.plot for one in leeks if not one.is_sale}
    spare = (n for n in range(pf.MAX_PLOT) if n not in used)
    by_key, plants, sales = {}, [], []
    for one in sorted(leeks, key=lambda one: (one.day, one.is_sale)):
        if one.result and not one.sold and one.plot < 0:
            one.plot = next(spare)  # 行情更正後又有持股：先借一格，下次存檔才固定下來
        if not one.is_sale and one.plot < 0:
            continue  # 根已經拔掉，收成箱裡有它
        key = f'{one.symbol}-{one.index}' if one.is_sale else str(one.plot)
        by_key[key] = one
        item = {'key': key, 'say': one.note}
        if one.is_sale:
            roots = [by_trade[one.symbol, n] for n in one.result.roots] if one.result else []
            sales.append(item | {'card': ui.harvest_card(one, roots), 'words': ui.harvest_words(one, roots), 'row': ui.harvest_row(one),
                                 'mark': mark_of(one), 'remove': removals(one)})
        else:  # change 是 None 表示這次沒有股價，田裡的那株維持原樣
            plants.append(item | {'card': ui.trade_card(one), 'plot': one.plot, 'symbol': one.symbol, 'day': one.trade['Date'], 'date': f'{one.day.month}/{one.day.day}',
                                  'change': round(one.result.growth, 6) if one.result else None, 'sold': one.sold,
                                  'sell': bool(one.result) and not one.sold, 'pull': bool(one.result) and one.sold})
    plants.sort(key=lambda plant: plant['plot'])

    action = farm(key='farm', data={'farm': 'demo' if is_demo() else 'mine', 'plants': plants, 'sales': sales,
                                    'bin': ui.bin_card(date.today().year, *leek.harvest(leeks, date.today().year)),
                                    'focus': st.session_state.get('focus')}, on_action_change=lambda: None).action
    st.caption('虛線是成本：漲了會長高、變茂盛，跌了會變矮、慢慢枯黃，賣掉才會割下去。')
    if action:
        chosen = by_key.get(action['key'])
        if action['name'] == 'new':
            write_dialog(portfolio, plot=action['plot'])
        elif chosen and action['name'] == 'sell' and chosen.result:
            write_dialog(portfolio, chosen)
        elif chosen and action['name'] == 'edit':
            edit_dialog(portfolio, chosen)
        elif chosen and action['name'] == 'pull' and chosen.result and chosen.sold and not chosen.is_sale:
            pulled = copy.deepcopy(portfolio)
            pf.pull(next(s for s in pulled if s['Symbol'] == chosen.symbol)['Transactions'][chosen.index])
            save_and_refresh(portfolio, pulled, None)
        elif chosen and action['name'] in dict(removals(chosen)) and action['mark'] == mark_of(chosen):
            remove(portfolio, chosen, action['name'])


@st.fragment
def holdings_page(holdings):
    """現在：手上有什麼、值多少。"""
    owned = sorted((h for h in holdings if h['summary']['held'] > 1e-6),
                   key=lambda h: h['summary']['value'] * h['fx'], reverse=True)
    if not owned:
        with st.container(key='scene'):
            with st.container(key='today'):
                assets_section(holdings)
        st.write('目前沒有持股，過去的交易都在日記裡。')
        return
    by_symbol = {h['stock']['Symbol']: h for h in owned}
    symbol = st.session_state.get('holding')
    symbol = symbol if symbol in by_symbol else next(iter(by_symbol))
    total = sum(h['summary']['value'] * h['fx'] for h in owned) or 1

    with st.container(key='scene'):
        with st.container(key='today'):
            assets_section(holdings)
        with st.container(key='list'):
            with st.container(key='sheet', gap=None):
                for key, h in by_symbol.items():
                    summary = h['summary']
                    with st.container(key=f'hold-{key}', gap=None):
                        st.html(ui.holding_row(key, h['stock']['Name'], summary['value'] * h['fx'],
                                               summary['value'] * h['fx'] / total, summary['unrealized'] * h['fx'],
                                               summary['unrealized'] / summary['holding_cost']))
                        st.button(f'看 {plain(key)}', key=f'show-{key}', on_click=select, args=('holding', key),
                                  type='primary' if key == symbol else 'tertiary')
        with st.container(key='panel', gap=None):
            h = by_symbol[symbol]
            currency = 'US$' if h['stock']['Market'] == '美股' else 'NT$'
            st.html(ui.holding_card(symbol, h['stock']['Name'], h['summary'], h['price'], currency))
            with st.container(key='chart', gap=None):
                period = st.segmented_control('期間', ['半年', '全部'], default='全部', required=True,
                                              label_visibility='collapsed')
                start = pd.Timestamp(date.today() - timedelta(days=180))
                close = h['close'] if period == '全部' else h['close'][h['close'].index >= start]
                if close.empty:
                    st.info('這段期間沒有行情。')
                else:
                    st.plotly_chart(ui.price_chart(close, h['trades'], h['summary']['average_cost'], currency),
                                    width='stretch', config={'displayModeBar': False})
    st.caption('市值與損益為台幣，現價與平均成本為原幣別。')


def review_page(holdings):
    """整體：所有交易加起來，到底有沒有贏大盤。"""
    compared = [h for h in holdings if h['comparison']]
    if not compared:
        st.write('今天還沒辦法和大盤比較，等行情恢復後再回來看看。')
        return
    cost, mine, benchmark = (sum(h['comparison'][k] * h['fx'] for h in compared)
                             for k in ('cost', 'profit', 'benchmark_profit'))
    names = ' 和 '.join(dict.fromkeys(pf.BENCHMARKS[h['stock']['Market']][0] for h in compared))
    gap = mine - benchmark
    title = (f'沒有白忙，你比大盤多賺 <span>{ui.money(gap)}</span>' if gap >= 0
             else f'白忙一場，直接買大盤會多賺 <span>{ui.money(-gap)}</span>')
    with st.container(key='scene'):
        with st.container(key='today'):
            st.html(ui.today_panel(date.today(), title, f'同樣投入 {ui.money(cost)}，到今天的結果：', []))
        with st.container(key='versus'):
            st.html(ui.versus([('你', '自己選股', mine, mine / cost), ('大盤', f'同一天改買 {names}', benchmark, benchmark / cost)]))
    st.caption('每次買入時，假設同一天用同樣的金額買進 0050（台灣 50）或 VOO（美國 S&P 500）；賣出幾成，就同步賣出幾成。'
               '兩邊都不計股息、手續費與稅，美元以目前匯率換算。')


def main():
    st.session_state.editing = False
    host = st.context.headers.get('Host', 'localhost').rsplit(':', 1)[0]
    if st.get_option('server.address') == 'localhost' and host not in ('localhost', '127.0.0.1', '[::1]'):
        st.stop()  # 別的網站可以把自己的網域指到這台電腦來偷看，所以只接受從本機網址打開
    try:
        portfolio = load()
    except pf.PortfolioFileError as e:
        # 停止執行，避免後續操作覆蓋原檔
        st.error(f'無法讀取 {(SAMPLE_FILE if is_demo() else DATABASE).name}，為避免覆蓋你的資料已停止執行。請修復或移走該檔案後重新整理。（{plain(e)}）')
        st.stop()

    if message := st.session_state.pop('message', None):
        st.toast(message)
    if show := st.session_state.pop('show', None):
        st.session_state.update(page='日記', focus=show)
    st.session_state.setdefault('page', '日記')

    with st.container(horizontal=True, vertical_alignment='center', horizontal_alignment='distribute'):
        st.html('<div class="brand">我的韭菜日記</div>', width='content')
        page = st.segmented_control('頁面', ['日記', '持股', '檢討'], required=True,
                                    label_visibility='collapsed', key='page') if portfolio else None

    if is_demo():
        st.caption('示範資料：交易與日記都是虛構的，行情是真的。你的修改不會存檔。')

    leeks, holdings = leek.plant(portfolio), []
    if portfolio:
        with st.spinner('正在整理行情'):
            quotes = market.fetch(portfolio)  # 1. 抓資料
        holdings, odd = pf.evaluate(portfolio, quotes)  # 2. 計算
        leek.update(leeks, holdings)  # 3. 更新進韭菜
        with st.container():  # 有沒有警告都佔同一個位置，下面的農場才不會重畫
            show_problems(portfolio, quotes, odd)

    if not portfolio:
        st.write('田裡還是空的。走到空地按 Z，種下第一筆買賣和當時的想法，之後回來看它長高，還是等著被割。')
        diary_page(portfolio, leeks)
        if st.button('先看示範'):
            st.session_state.pop('demo', None)
            st.query_params['demo'] = '1'
            st.rerun()
    else:
        watch_prices(portfolio, quotes.prices)
        if page == '日記':
            diary_page(portfolio, leeks)
        elif not holdings:
            st.write('現在拿不到股價，等行情恢復後再回來看看。')
        elif page == '持股':
            holdings_page(holdings)
        else:
            review_page(holdings)
        # 匯率服務的使用條款要求在用到匯率的頁面附上這個連結
        st.caption('股價來自 Yahoo Finance，匯率：[Rates By Exchange Rate API](https://www.exchangerate-api.com)')


main()
