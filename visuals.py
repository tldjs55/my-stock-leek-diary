"""畫面元件：樣式、日記的對話框、持股列表與走勢圖。使用者輸入的文字一律先跳脫。"""
from datetime import date
from html import escape

import plotly.graph_objects as go

import portfolio as pf

INK, RED, GREEN = '#2A170C', '#C5281C', '#17733A'  # 台股慣例：紅漲綠跌

FORM_KEYS = '<div class="keys"><span><kbd>↑↓←→</kbd> 移動 <kbd>Z</kbd> 確定 <kbd>X</kbd> 取消</span><span>直接打字 <kbd>↑↓</kbd> 選股票 <kbd>Z</kbd> 確定</span><span>直接打字 <kbd>↓</kbd> 打完了</span><span><kbd>←→</kbd> 年月日 <kbd>↑↓</kbd> 加減 <kbd>Z</kbd> 確定 <kbd>X</kbd> 返回</span><span><kbd>↑↓</kbd> 加減，或直接打數字 <kbd>Z</kbd> 確定 <kbd>X</kbd> 返回</span></div>'

CSS = '''<style>
/* 俐方體 11 號，SIL Open Font License；18px 在高解析度螢幕上剛好是整數倍，筆畫最清楚 */
@font-face{font-family:"Cubic 11";src:url("app/static/Cubic_11.woff2") format("woff2");font-display:swap}
/* 整個介面都是像素風：同一套點陣字、方角、硬邊陰影。字級只用 18、24、36，點陣字才不會糊 */
:root{--ink:#3A2417;--cream:#FFF9E6;--sand:#F6E3B4;--gold:#FFD65C;
--window:linear-gradient(#34559E 0 14%,#2E4D93 0 30%,#284486 0 48%,#223B78 0 66%,#1C3269 0 84%,#172A5B 0);
--frame:0 -3px #fff,0 3px #fff,-3px 0 #fff,3px 0 #fff,0 -6px #14224F,0 6px #14224F,-6px 0 #14224F,6px 0 #14224F,-3px -3px #14224F,3px -3px #14224F,-3px 3px #14224F,3px 3px #14224F}
body,body *{font-synthesis:none;-webkit-font-smoothing:none;font-weight:400!important}
.stApp{background:#CDE5A3 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='96' shape-rendering='crispEdges'%3E%3Cpath fill='%23BAD88B' d='M12 15h3v6h-3zM18 12h3v9h-3zM66 57h3v6h-3zM72 54h3v9h-3zM36 78h3v6h-3zM81 21h3v3h-3zM24 45h3v3h-3z'/%3E%3Cpath fill='%23DDF0BA' d='M48 30h3v3h-3zM9 66h3v3h-3zM84 87h3v3h-3z'/%3E%3C/svg%3E")}
.stApp header{background:transparent}
.block-container{max-width:1160px;padding-top:2.25rem;padding-bottom:4rem}
.up{color:#C5281C}.down{color:#17733A}
.brand{font-size:24px;color:#2A170C;white-space:nowrap}
small{font-size:18px;color:#5B4633}
.stSkillsNudge{display:none}  /* Streamlit 給開發者的推廣視窗 */
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p{font-size:18px;color:#4A3A22;opacity:1}
[data-testid="stWidgetLabel"] p,.stApp input,[role="dialog"] input,[data-baseweb] *{font-size:18px}
svg{shape-rendering:crispEdges}

/* 按鈕：木牌的亮邊與暗邊，按下去會沉 */
.stButton button,[data-testid="stSegmentedControl"] button,[data-testid="stButtonGroup"] button{border:3px solid var(--ink)!important;background:var(--sand);color:#2A170C;box-shadow:inset 3px 3px #FFF4D2,inset -3px -3px #D9B877;transition:none}
.stButton button p,[data-testid="stButtonGroup"] button p{font-size:18px}
.stButton button:hover,[data-testid="stButtonGroup"] button:hover{background:var(--gold);color:#2A170C}
.stButton button:active{box-shadow:inset -3px -3px #FFF4D2,inset 3px 3px #D9B877}
.stButton button[kind="primary"]{background:#2F7D3B;color:#fff;box-shadow:inset 3px 3px #58A85C,inset -3px -3px #1D5A2A}
.stButton button[kind="primary"]:hover{background:#38904A;color:#fff}
.stButton button:disabled{background:#D9CDB0;color:#7A6A55;box-shadow:none}
[data-testid="stButtonGroup"] button[aria-checked="true"]{background:var(--gold)!important;color:#2A170C!important;box-shadow:inset 3px 3px #D9A92F}
button:focus-visible{outline:3px solid #1C3269!important;outline-offset:2px}

/* 表單視窗 */
[role="dialog"]{background:var(--sand)!important;border:4px solid var(--ink)!important;box-shadow:inset 0 0 0 4px #C08A55!important}
[role="dialog"] h2,[role="dialog"] h2 *{font-size:24px}
[role="dialog"] [data-baseweb="input"],[role="dialog"] [data-baseweb="select"]>div,[role="dialog"] [data-baseweb="base-input"],[data-testid="stNumberInputContainer"]{background:var(--cream)!important}
[role="dialog"] input{border-width:0}
[data-testid="stSelectbox"] .react-aria-ComboBox>[role="group"],[data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"],[data-testid="stDateInput"] [data-baseweb="input"],[data-testid="stDateInputField"]{border-width:3px!important}
[data-testid="InputInstructions"]{display:none}  /* 會壓到數字 */
.keys{color:#5B4633}.keys kbd{font:inherit;background:var(--ink);color:var(--cream);padding:0 7px;margin-left:12px}.keys kbd:first-child{margin-left:0}
.keys{display:grid}.keys span{grid-area:1/1} /* 幾種說明疊在同一格，切換時高度不變，下面的欄位才不會跳動 */
@media(pointer:coarse){.keys{display:none}}
.keys span:not(:first-child),[role="dialog"][data-typing^="st"] .keys span:first-child{visibility:hidden}
[role="dialog"][data-typing="stSelectbox"] .keys span:nth-child(2),[role="dialog"][data-typing="stTextInput"] .keys span:nth-child(3),[role="dialog"][data-typing="stDateInput"] .keys span:nth-child(4),[role="dialog"][data-typing="stNumberInput"] .keys span:nth-child(5){visibility:visible}
[role="dialog"] :is([data-testid="stSelectbox"],[data-testid="stTextInput"],[data-testid="stDateInput"],[data-testid="stNumberInput"]):focus{outline:0}

/* 正在填的那一格：標籤反白、外圍金框 */
[role="dialog"] :is([data-testid="stSelectbox"] .react-aria-ComboBox>[role="group"],[data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"],[data-testid="stDateInputField"]){border-color:var(--ink)!important}
[role="dialog"] :is([data-testid="stSelectbox"] .react-aria-ComboBox>[role="group"],[data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"],[data-testid="stDateInputField"],[data-testid="stButton"] button,summary):focus-within,[role="dialog"] [data-testid="stSelectbox"]:focus .react-aria-ComboBox>[role="group"],[role="dialog"] [data-testid="stTextInput"]:focus [data-testid="stTextInputRootElement"],[role="dialog"] [data-testid="stNumberInput"]:focus [data-testid="stNumberInputContainer"],[role="dialog"] [data-testid="stDateInput"]:focus [data-testid="stDateInputField"]{box-shadow:0 0 0 4px var(--gold),0 0 0 7px var(--ink)!important;outline:0!important}
[role="dialog"] [data-testid="stElementContainer"]:focus-within [data-testid="stWidgetLabel"] p{background:var(--ink);color:var(--gold);padding:0 8px}
[role="dialog"] [data-testid="stElementContainer"]:focus-within [data-testid="stWidgetLabel"] p::before{content:"▶ "}
[data-testid="stSelectboxVirtualDropdown"]{background:var(--window)!important;box-shadow:var(--frame)!important;border:0!important;border-radius:0!important}
[data-testid="stSelectboxVirtualDropdown"] [role="listbox"],[data-testid="stSelectboxVirtualDropdown"] [role="option"],[data-testid="stSelectboxVirtualDropdown"] [data-item-hl]{background:none!important;color:#fff!important;border-radius:0!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"] [data-item-hl]{padding-left:32px!important;position:relative}
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:is([data-focused],[data-hovered]) [data-item-hl]{background:var(--gold)!important;color:var(--ink)!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:is([data-focused],[data-hovered]) [data-item-hl]::before{content:"▶";position:absolute;left:8px}
body:has([role="dialog"][data-keys]:not([data-mouse])) [data-testid="stDateInputCalendar"]{display:none!important}
/* 進到內層：底色變白，看得出正在改哪一格 */
[role="dialog"] :is([data-testid="stNumberInputContainer"],[data-testid="stTextInputRootElement"],[data-testid="stDateInputField"]):focus-within{background:#fff!important}
[role="dialog"] [role="spinbutton"]:focus{background:var(--ink)!important;color:var(--gold)!important}
[data-testid="stAlertContainer"]{border:0;background:var(--window);box-shadow:var(--frame);color:#fff;margin:6px}
[data-testid="stExpander"] details{background:var(--cream)}

/* 持股：清單在左、選中的股票在右，右側固定在畫面上 */
.st-key-scene{display:grid;grid-template-columns:minmax(0,1fr) 400px;background:#80543A;border:4px solid var(--ink);box-shadow:inset 0 0 0 3px #C08A55;overflow:clip;gap:0}
.st-key-scene>*{min-width:0;width:auto!important}
.st-key-scene>:has(.st-key-today){grid-column:1/-1}
.st-key-scene>:has(.st-key-panel){position:sticky;top:4.25rem;align-self:start;z-index:5}
.st-key-today{padding:18px 18px 8px}
.st-key-panel{position:relative;padding:10px 15px 15px 6px}
.today,.bar,.menu{color:#fff;background:var(--window);box-shadow:var(--frame)}
.today{padding:14px 22px;display:flex;flex-wrap:wrap;gap:14px 36px;align-items:center;justify-content:space-between}
.today small{color:#C9D6F5}.today .verdict{flex:1 1 420px}
.today h1{font-size:24px;line-height:1.5;margin:2px 0;padding:0;color:#fff}
.today h1 span{white-space:nowrap;color:#FFE38A}
.today p{margin:0;line-height:1.6}
.figures{display:flex;flex-wrap:wrap;gap:10px 24px}
.figures strong{display:block;font-size:18px;white-space:nowrap}

/* 日記：像素農場 */
.farm{position:relative;border:4px solid var(--ink);box-shadow:inset 0 0 0 3px #C08A55;background:#80543A;color:#2A170C;overflow:hidden}
.farm canvas{display:block;margin:0 auto;image-rendering:pixelated;outline:0;touch-action:manipulation;-webkit-tap-highlight-color:transparent}
/* 對話框：藍底白框 */
.bar{position:relative;min-height:128px;padding:10px 20px;margin:6px;line-height:1.7}
.who b{font-size:24px;margin-right:10px;color:#FFE38A}
.who em{font-style:normal;margin-left:16px;white-space:nowrap}.bar .up{color:#FFA79B}.bar .down{color:#93E3A0}
.bar .card div+div span{margin-left:14px;white-space:nowrap}
.bar kbd{font:inherit;background:#fff;color:#2B4A8F;padding:0 7px}
.line{display:none;margin:2px 0 0;font-size:18px;overflow-wrap:anywhere}.line span+span{opacity:0}
.talking .line{display:block}
.more{display:none;position:absolute;right:16px;bottom:4px;font-style:normal}.ready:not(.talking) .more{display:block}
@media(prefers-reduced-motion:no-preference){.more{animation:nudge .8s steps(2) infinite}}
@keyframes nudge{to{translate:0 6px}}
.menu{position:absolute;right:3px;bottom:calc(100% + 15px);min-width:190px;padding:6px}
.menu[hidden]{display:none}
.menu.list{overflow-y:auto;scroll-padding:6px 0 48px;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:#fff transparent;padding-bottom:0}
.menu.list button{display:flex;gap:12px;align-items:center;white-space:nowrap}.menu.list b{font-weight:400;color:#FFE58A;min-width:66px}.menu.list span{margin-left:auto}.menu.list em,.menu.list em i{font-style:normal}.menu.list em{min-width:104px;text-align:right}.bar .card .sum span{margin:0 1em 0 0}@media(max-width:700px){.menu.list button{gap:8px;padding-left:26px;padding-right:8px}.menu.list b{min-width:44px}.menu.list em{min-width:0}.menu.list em i{display:none}}
.menu.list button:last-child{position:sticky;bottom:0;background:#182A5C;border-top:2px solid #fff;padding-bottom:8px}.menu.list button.on:last-child{background:#4A5F9A}
.menu button{display:block;width:100%;font:inherit;text-align:left;color:#fff;background:none;border:0;padding:4px 12px 4px 32px;position:relative}
.menu button.on{background:rgba(255,255,255,.2)}.menu button.on::before{content:"";position:absolute;left:12px;top:50%;margin-top:-9px;width:9px;height:18px;background:#fff;clip-path:polygon(0 0,3px 0,3px 3px,6px 3px,6px 6px,9px 6px,9px 12px,6px 12px,6px 15px,3px 15px,3px 18px,0 18px)}
.pad{display:none;padding:12px 14px;background:var(--ink);touch-action:none;grid-template:repeat(3,44px)/repeat(3,44px) 1fr 62px 56px;gap:0}
.pad button{font:inherit;color:#2A170C;background:var(--sand);border:0;box-shadow:inset 3px 3px #FFF4D2,inset -3px -3px #C99F5E;padding:0;touch-action:none;user-select:none;-webkit-user-select:none}
.pad button:active{background:var(--gold)}
.pad [data-way="up"]{grid-area:1/2}.pad [data-way="left"]{grid-area:2/1}.pad [data-way="right"]{grid-area:2/3}.pad [data-way="down"]{grid-area:3/2}
/* 和鍵盤一樣，Z 在左、X 在右 */
.pad [data-way="x"],.pad [data-way="z"]{grid-row:2;width:54px;height:54px;margin-top:-5px;font-size:24px;clip-path:polygon(6px 0,48px 0,48px 3px,51px 3px,51px 6px,54px 6px,54px 48px,51px 48px,51px 51px,48px 51px,48px 54px,6px 54px,6px 51px,3px 51px,3px 48px,0 48px,0 6px,3px 6px,3px 3px,6px 3px)}
.pad [data-way="z"]{grid-column:5;background:var(--gold)}.pad [data-way="x"]{grid-column:6}
@media(pointer:coarse){.pad{display:grid}}

.page,.st-key-chart,.st-key-sheet,.races{background:var(--cream);color:#2A170C}
.page{padding:14px 16px 0;border:3px solid var(--ink);border-bottom:0}
.head{display:flex;justify-content:space-between;align-items:center;line-height:1.3}
.head b{font-size:24px}
.name{font-size:18px;color:#5B4633;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.numbers{display:flex;justify-content:space-between;gap:10px;margin:12px 0;padding:10px 0;border:solid #D9C79C;border-width:3px 0}
.numbers small{display:block;white-space:nowrap}.numbers b{white-space:nowrap}
.kind{display:inline-block;font-style:normal;color:#fff;background:#C5281C;padding:0 7px;margin-right:8px}
.kind.sell{background:#17733A}
.page.stock{display:flow-root}
.st-key-chart{border:3px solid var(--ink);border-top:0;padding:0 16px 14px}
/* 持股清單：整列都能點，選中的那列上色 */
.st-key-list{padding:10px 9px 15px 15px}
.st-key-sheet{border:3px solid var(--ink);overflow:hidden}
[class*="st-key-hold-"]{position:relative;border-bottom:3px solid #E6D7B0}
[class*="st-key-hold-"]:hover{background:#FFF0C4}
[class*="st-key-hold-"]:has(button[kind="primary"]){background:var(--gold)}
.hold{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr) minmax(0,1fr);gap:16px;align-items:center;padding:10px 18px;color:#2A170C}
.hold>div+div{text-align:right}.hold b{display:block;white-space:nowrap}.hold small{display:block}
.hold .up{color:#B32116}.hold .down{color:#17652F}.hold .up small,.hold .down small{color:inherit}
[class*="st-key-hold-"] [data-testid="stElementContainer"]:has(.stButton),[class*="st-key-hold-"] .stButton{position:absolute!important;inset:0;width:100%!important;height:100%!important}
[class*="st-key-hold-"] .stButton button{width:100%;height:100%;padding:0;border:0!important;background:transparent!important;box-shadow:none!important}
[class*="st-key-hold-"] .stButton button p{opacity:0}
[class*="st-key-hold-"] .stButton button:focus-visible{outline-offset:-4px}
/* 檢討：你和大盤的血條 */
.st-key-scene>:has(.st-key-versus){grid-column:1/-1}
.st-key-versus{padding:10px 15px 15px}
.races{border:3px solid var(--ink);padding:4px 18px}
.race{display:grid;grid-template-columns:13em minmax(0,1fr) 10em;gap:20px;align-items:center;padding:14px 0}
.race+.race{border-top:3px solid #E6D7B0}
.race b{display:block;font-size:24px;white-space:nowrap}.race small{display:block}
.race>:last-child{text-align:right}.race>:last-child small{color:inherit}
.track{position:relative;height:30px;background:#5B4633;border:3px solid var(--ink)}
.track i{position:absolute;top:0;height:100%;background:repeating-linear-gradient(90deg,transparent 0 12px,rgba(58,36,23,.5) 12px 15px),linear-gradient(#D9CDB0 0 25%,#B5A680 0 75%,#8E7F5C 0)}
.race:first-child .track i{background:repeating-linear-gradient(90deg,transparent 0 12px,rgba(58,36,23,.5) 12px 15px),linear-gradient(#A6E283 0 25%,#5DB04F 0 75%,#3C8A3C 0)}
@media(max-width:760px){
 .st-key-page{order:3}
 .st-key-scene{grid-template-columns:minmax(0,1fr)}
 .st-key-today{padding:14px 14px 6px}.today{padding:10px 14px}
 .race{grid-template-columns:minmax(0,1fr) auto;gap:8px 12px}.race .track{grid-column:1/-1;grid-row:2;height:24px}
 .st-key-versus{padding:8px 11px 11px}.races{padding:4px 12px}
 .st-key-scene>:has(.st-key-panel){top:auto;bottom:0;order:3}
 .st-key-panel{padding:8px;background:#80543A;border-top:4px solid var(--ink);max-height:48vh;overflow-y:auto}
 .numbers{margin:8px 0;padding:6px 0;gap:6px}
 .bar{padding:8px 12px}.who em{margin-left:6px}.talking .card div+div{display:none}
 .st-key-list{padding:8px 11px}.hold{gap:8px;padding:10px;grid-template-columns:minmax(0,.75fr) minmax(0,1fr) minmax(0,1.1fr)}
 .st-key-panel:has(.st-key-chart){max-height:38vh}
}
</style>'''


def money(value, sign=False):
    prefix = '-' if value < 0 else '+' if sign and value > 0 else ''
    return f'{prefix}NT${abs(value):,.0f}'


def tone(value):
    return 'up' if value > 0 else 'down' if value < 0 else ''


# 像素農場的外框；畫面由 sprites.js 與 farm.js 畫在 canvas 上
FARM = '''<div class="farm"><canvas tabindex="0" role="application" aria-label="韭菜田：方向鍵走路，Z 對話或確定，X 取消"></canvas>
<div class="bar"><div class="card" aria-live="polite"></div><p class="line"><span></span><span></span></p><i class="more">▼</i><div class="menu" hidden></div></div>
<div class="pad"><button data-way="up" aria-label="往上">▲</button><button data-way="left" aria-label="往左">◀</button>
<button data-way="right" aria-label="往右">▶</button><button data-way="down" aria-label="往下">▼</button>
<button data-way="z" aria-label="對話或確定">Z</button><button data-way="x" aria-label="取消">X</button></div></div>'''


def today_panel(today, title, detail, figures):
    cells = ''.join(f'<div><small>{label}</small><strong>{money(value, signed)}</strong><small>{note}</small></div>'
                    for label, value, signed, note in figures)
    return (f'<div class="today"><div class="verdict"><small>今天，{today.year} 年 {today.month} 月 {today.day} 日</small>'
            f'<h1>{title}</h1><p>{detail}</p></div>'
            + (f'<div class="figures">{cells}</div>' if cells else '') + '</div>')


def versus(rows):
    """你和大盤的損益長條：(名稱, 說明, 損益, 報酬率)。虧損往零的左邊畫。"""
    values = [value for _, _, value, _ in rows]
    low, high = min(0, *values), max(0, *values)
    scale = (high - low) or 1
    html = ''
    for name, note, value, rate in rows:
        left = (min(value, 0) - low) / scale * 100
        html += (f'<div class="race"><div><b>{escape(name)}</b><small>{escape(note)}</small></div>'
                 f'<div class="track"><i style="left:{left:.1f}%;width:{abs(value) / scale * 100:.1f}%"></i></div>'
                 f'<div class="{tone(value)}"><b>{money(value, True)}</b><small>{rate:+.1%}</small></div></div>')
    return f'<div class="races">{html}</div>'


def _hindsight(leek):
    """用現在的結果回應當時的決定：(標題, 數字, 顏色)。"""
    if not leek.result:
        return '暫時沒有股價', '', ''
    return ('賣掉' if leek.sold else '目前') + ('賺' if leek.gain >= 0 else '賠'), money(abs(leek.gain)), tone(leek.gain)


def _card_head(symbol, name, side=''):
    return (f'<div class="head"><b>{escape(symbol)}</b><span>{side}</span></div>'
            f'<div class="name">{escape(name)}</div>')


def trade_card(leek):
    """田裡的韭菜：種下時的內容與到現在的結果。當時寫的話在對話時才逐字出現。"""
    day, trade, result = leek.day, leek.trade, leek.result
    details = [f'{trade["Quantity"]:,} 股', f'成本價 {leek.currency}{trade["Price"]:,.2f}']
    if not leek.sold and leek.left < (result.quantity if result else trade['Quantity']) - 0.5:
        details.append(f'還剩 {leek.left:,.0f} 股')
    if result and result.quantity != trade['Quantity']:
        details.append(f'分割後相當於 {result.quantity:,.0f} 股，每股 {leek.currency}{result.price:,.2f}')
    if leek.late_days > 7:
        details.append(f'{leek.late_days} 天後才補寫')
    label, value, color = _hindsight(leek)
    return (f'<div class="who"><b>{escape(leek.symbol)}</b><span>{escape(leek.name)}</span>'
            f'<em class="{color}">{label} {value}</em></div>'
            f'<div><i class="kind">{trade["Type"]}</i>{day.year}/{day.month}/{day.day}'
            f'{"".join(f"<span>{text}</span>" for text in details)}</div>')


def harvest_card(leek, roots):
    """收成箱裡的韭菜：只看這一株賺還是賠。roots 是它從哪幾株割下來的。"""
    result, dates = leek.result, [*sorted(root.day for root in roots)[:1], leek.day]
    grown = ' → '.join(f'{day.year}/{day.month}/{day.day}' for day in dates)
    details = [f'{leek.trade["Quantity"]:,} 股']
    head = '<em>暫時沒有股價</em>'
    if result:
        head = f'<em class="{tone(leek.gain)}">{"賺" if leek.gain >= 0 else "賠"} {money(abs(leek.gain))}</em>'
        details = [f'{result.quantity:,.0f} 股', f'每股 {leek.currency}{result.cost / result.quantity:,.2f} → {leek.currency}{result.price:,.2f}']
    return (f'<div class="who"><b>{escape(leek.symbol)}</b><span>{escape(leek.name)}</span>{head}</div>'
            f'<div>{grown}{"".join(f"<span>{text}</span>" for text in details)}</div>')


def harvest_words(leek, roots):
    """收成箱裡的韭菜說的話：種下時和收成時各寫了什麼。"""
    said = [('種下時', root.note) for root in roots] + [('收成時', leek.note)]
    return '，'.join(f'{when}「{note}」' for when, note in said if note)


def harvest_row(leek):
    """收成箱清單裡的一列。"""
    day = leek.day
    gain = f'<em class="{tone(leek.gain)}">{money(leek.gain, True).replace("NT$", "<i>NT$</i>")}</em>' if leek.result else '<em></em>'
    return f'<b>{escape(leek.symbol)}</b><span>{day.year}/{day.month}/{day.day}</span>{gain}'


def bin_card(year, count, gain, total_count, total, unknown):
    """走近收成箱時看到的：今年實際收成如何。"""
    word = lambda value: '賺' if value >= 0 else '賠'  # noqa: E731
    head = f'<em class="{tone(gain)}">{year} 年實際{word(gain)} {money(abs(gain))}</em>' if count else f'<em>{year} 年還沒有收成</em>'
    parts = [f'今年收成 {count} 次'] if count else []
    if total_count > count:
        parts.append(f'歷年共 {total_count} 次，{word(total)} {money(abs(total))}')
    if unknown:
        parts.append(f'{unknown} 次暫時沒有股價，還沒算進去')
    return (f'<div class="who"><b>收成箱</b>{head}</div><div class="sum">{"".join(f"<span>{part}</span>" for part in parts)}</div>'
            '<div>按 <kbd>Z</kbd> 打開清單。</div>')


def holding_card(symbol, name, summary, price, currency):
    """選中的股票：清單上沒有的細節。"""
    facts = (('股數', f'{summary["held"]:,.0f}'), ('平均成本', f'{currency}{summary["average_cost"]:,.2f}'),
             ('現價', f'{currency}{price:,.2f}'))
    cells = ''.join(f'<div><small>{label}</small><b>{value}</b></div>' for label, value in facts)
    return f'<div class="page stock">{_card_head(symbol, name)}<div class="numbers">{cells}</div></div>'


def holding_row(symbol, name, value, share, profit, change):
    return (f'<div class="hold"><div><b>{escape(symbol)}</b><small class="name">{escape(name)}</small></div>'
            f'<div><b>{money(value)}</b><small>占 {share:.0%}</small></div>'
            f'<div class="{tone(profit)}"><b>{money(profit, True)}</b><small>{change:+.1%}</small></div></div>')


def price_chart(close, trades, average_cost, currency):
    fig = go.Figure(go.Scatter(x=close.index, y=close, mode='lines', name='收盤價', line=dict(color=INK, width=3, shape='hv'),
                               hovertemplate='%{x|%Y-%m-%d}<br>' + currency + '%{y:,.2f}<extra></extra>'))
    if average_cost:
        fig.add_hline(y=average_cost, line=dict(color='#8F5A2E', dash='dash', width=3),
                      annotation_text=f'平均成本 {currency}{average_cost:,.2f}', annotation_position='bottom right')
    for kind, color, symbol in ((pf.BUY, RED, 'square'), (pf.SELL, GREEN, 'cross')):
        points = [t for t in trades if t['Type'] == kind and t['Date'] >= str(close.index[0].date())]
        if points:
            fig.add_trace(go.Scatter(
                x=[t['Date'] for t in points], y=[t['Price'] for t in points], mode='markers', name=kind,
                marker=dict(color=color, size=15, symbol=symbol, line=dict(color='#3A2417', width=3)),
                hovertemplate='%{x|%Y-%m-%d} ' + kind + '<br>' + currency + '%{y:,.2f}<extra></extra>'))
    fig.update_layout(height=250, margin=dict(l=4, r=4, t=30, b=4), font=dict(color=INK, size=12, family='"Cubic 11", "PingFang TC", monospace'),
                      plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)', hoverlabel=dict(font_size=18),
                      legend=dict(orientation='h', y=1.16, x=0),
                      xaxis=dict(showgrid=False, tickformat='%Y/%m', nticks=4), yaxis=dict(gridcolor='#E6D7B0', gridwidth=2, tickformat=',.0f'))
    return fig
