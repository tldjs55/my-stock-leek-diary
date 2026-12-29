// 表單的鍵盤操作，分兩層：
// 外層：方向鍵在一整塊一整塊的欄位之間移動，Z 進去，X 取消整張表單。
// 內層：日期用左右選年月日、上下加減；價格和股數用上下加減，也能直接打數字；Z 確定並到下一塊，X 回到外層。
// 打字的欄位（股票、一句話）在內層時，Z 和 X 就是一般的字，打完用方向鍵移開。
const FIELDS = ['stSelectbox', 'stDateInput', 'stNumberInput', 'stTextInput', 'stButton', 'stExpander'].map((id) => `[data-testid="${id}"]`).join()
const TEXT = ['stSelectbox', 'stTextInput'], VALUE = ['stDateInput', 'stNumberInput'] // 有內層的欄位

export default function ({ parentElement, data, setTriggerValue }) {
  const dialog = parentElement.closest('[role="dialog"]')
  if (!dialog) return
  dialog.closing = { ...data, send: setTriggerValue } // 收盤價，由下面的 follow 填
  if (dialog.dataset.keys) return // 內容重畫時會再呼叫一次；同一個視窗只掛一次，視窗關掉就一起消失
  dialog.dataset.keys = 'on'
  const touch = matchMedia('(pointer:coarse)').matches // 手機上自動對焦會一直跳出鍵盤
  let last = null, deep = false, part = 2, browsing = false, tabbed = false // deep：在內層；part：年月日的哪一個，先停在最常改的日；browsing：在清單裡用方向鍵選，不是在打字
  const cross = () => dialog.querySelector('button[aria-label="Close"]')
  const lost = (active = document.activeElement) => !active || active === document.body || active === dialog || active === cross() && !tabbed // 欄位重畫時，焦點會被移到右上角的關閉

  const fields = () => [...dialog.querySelectorAll(FIELDS)].filter((field) => field.offsetHeight && !field.querySelector(':scope > button:disabled'))
  const kindOf = (field) => field.dataset.testid
  const nameOf = (field) => { // 欄位重畫後，用種類和順序認回同一格
    const same = fields().filter((other) => kindOf(other) === kindOf(field))
    return `${kindOf(field)}/${same.indexOf(field)}`
  }
  const partsOf = (field) => [...field.querySelectorAll('[role="spinbutton"]')]
  const targetOf = (field) => kindOf(field) === 'stDateInput' ? partsOf(field)[part] ?? partsOf(field).at(-1) : field.querySelector({ stButton: 'button', stExpander: 'summary' }[kindOf(field)] ?? 'input')
  const current = () => fields().find((field) => field.contains(document.activeElement))
  const inside = () => { const field = current(); return !!field && [...TEXT, ...VALUE].includes(kindOf(field)) && document.activeElement !== field } // 在內層
  const typing = () => inside() && TEXT.includes(kindOf(current()))
  const go = (field, enter = false) => {
    const block = field && !enter && [...TEXT, ...VALUE].includes(kindOf(field))
    if (block) field.tabIndex = -1 // 焦點放在外框，還不能打字，中文輸入法也不會攔走 Z
    const target = block ? field : field && targetOf(field)
    if (!target) return
    last = nameOf(field)
    browsing = false
    target.focus()
    if (enter && target.select) target.select() // 直接打字就會取代
    field.scrollIntoView({ block: 'nearest' })
  }
  const top = (field) => field.getBoundingClientRect().top
  const sameRow = (a, b) => Math.abs(top(a) - top(b)) < 12

  // 上下換列，左右換同一列的隔壁
  function neighbour(field, way) {
    const all = fields(), at = all.indexOf(field)
    if (way === 'ArrowLeft' || way === 'ArrowRight') {
      const next = all[at + (way === 'ArrowRight' ? 1 : -1)]
      return next && sameRow(next, field) ? next : null
    }
    if (way === 'ArrowDown') return all.slice(at + 1).find((other) => !sameRow(other, field))
    const above = all.slice(0, at).filter((other) => !sameRow(other, field)).at(-1)
    return above && all.find((other) => sameRow(other, above))
  }

  const press = (target, key) => target.dispatchEvent(new KeyboardEvent('keydown', { key, code: key, bubbles: true, cancelable: true }))
  // 選好股票後，下面的欄位要等一下才出現；這段時間如果自己移開了就不搶
  function advance(field, tries = 60) {
    const now = current()
    if (now ? nameOf(now) !== nameOf(field) || typing() : !lost()) return
    const all = fields(), next = now && all[all.indexOf(now) + 1]
    if (next) go(next)
    else if (tries) setTimeout(() => advance(field, tries - 1), 50)
  }

  function keydown(event) {
    const { key } = event
    if (event.isTrusted) {
      tabbed = key === 'Tab'
      delete dialog.dataset.mouse
    }
    if (!dialog.isConnected) return removeEventListener('keydown', keydown, true)
    if (!event.isTrusted || event.metaKey || event.ctrlKey || event.altKey) return
    const field = current(), active = document.activeElement, listed = active.getAttribute('aria-expanded') === 'true' && active.role === 'combobox'
    const writing = typing() && !(listed && browsing)
    if (!field && !lost()) return
    if (writing && (event.isComposing || event.keyCode === 229)) return // 選字中的方向鍵與 Enter 留給輸入法
    const yes = key === 'Enter' || !writing && event.code === 'KeyZ', no = !writing && event.code === 'KeyX' // 看按鍵位置，注音輸入法開著也有效
    if (!yes && !no && (key.length === 1 || key === 'Backspace')) browsing = false // 又繼續打字
    const take = () => { event.preventDefault(); event.stopPropagation() }
    if (key === 'Escape') return take() // 取消只用 X
    if (!key.startsWith('Arrow') && !yes && !no) {
      if (/^\d$/.test(key) && field && active === field && kindOf(field) === 'stNumberInput') go(field, true) // 選到價格或股數時直接打數字也可以
      return
    }
    if (event.shiftKey && !yes && !no) return
    if ((yes || no) && event.repeat) return take() // 按著不放只算一次
    if (no && !listed) { take(); return inside() ? go(field) : cross()?.click() }
    if (listed) { // 清單打開時：上下選，確定就選那一檔並到下一格，取消就收起清單
      if (key === 'ArrowUp' || key === 'ArrowDown') {
        if (!browsing && active.getAttribute('aria-activedescendant')) take() // 第一檔已經反白，先停在這一檔
        browsing = true
      }
      if (no) { take(); return go(field) } // 焦點移開，清單就收起來
      if (!yes) return
      if (key !== 'Enter') {
        take()
        press(active, 'Enter')
      }
      return void setTimeout(() => {
        if (document.activeElement !== active || active.getAttribute('aria-expanded') === 'true') return
        go(field)
        advance(field)
      }, 60)
    }
    if (!field) { take(); return go(fields()[0]) }
    const kind = kindOf(field), side = key === 'ArrowLeft' || key === 'ArrowRight'
    if (yes) {
      take()
      if (kind === 'stButton' || kind === 'stExpander') active.click()
      else if (inside()) kind === 'stSelectbox' ? go(field) : go(fields()[fields().indexOf(field) + 1])
      else {
        part = 2
        go(field, true)
        if (kind === 'stSelectbox') press(targetOf(field), 'ArrowDown') // 打開清單，還是在打字
      }
      return
    }
    if (inside() && kind === 'stDateInput') {
      const parts = partsOf(field), at = parts.indexOf(active)
      if (!side && at >= 0) return // 上下加減由欄位自己處理
      take()
      part = Math.max(0, Math.min(parts.length - 1, (at < 0 ? part : at) + (at < 0 || !side ? 0 : key === 'ArrowRight' ? 1 : -1)))
      return parts[part].focus()
    }
    if (inside() && kind === 'stNumberInput') {
      if (active.matches('input')) return
      take()
      return go(field, true)
    }
    if (side && writing) return // 在文字裡移動游標
    take()
    go(neighbour(field, key))
  }

  const focusin = () => {
    const field = current()
    if (field) {
      last = nameOf(field)
      deep = inside()
      if (partsOf(field).includes(document.activeElement)) part = partsOf(field).indexOf(document.activeElement)
    }
    dialog.dataset.typing = inside() ? kindOf(field) : '' // 上方的按鍵說明跟著換
  }
  // 改日期或買賣會重畫欄位，焦點不見時放回原來那格
  const restore = () => {
    if (touch || pressing || !last || !lost()) return
    go(fields().find((field) => nameOf(field) === last), deep)
  }
  // 滑鼠按著的時候不搶焦點，不然畫面一捲，就點不到原本那顆按鈕
  let pressing = false
  dialog.addEventListener('pointerdown', (event) => {
    pressing = true
    dialog.dataset.mouse = 'on' // 用滑鼠點日期才打開月曆，鍵盤操作時會擋住下面的欄位
    const field = fields().find((each) => each.contains(event.target))
    if (field) last = nameOf(field)
    addEventListener('pointerup', () => setTimeout(() => { pressing = false }, 50), { once: true, capture: true })
    addEventListener('pointercancel', () => { pressing = false }, { once: true, capture: true })
  }, true)
  const observer = new MutationObserver(restore)
  observer.observe(dialog, { childList: true, subtree: true })
  addEventListener('keydown', keydown, true) // 掛在 window 才會比下拉選單自己的監聽早收到
  dialog.addEventListener('focusin', focusin)
  let tries = 0
  const start = !touch && setInterval(() => { // 等欄位畫好，再把焦點放到第一個要填的；電腦忙的時候會慢一點
    const field = fields().find((each) => data.typing ? TEXT.includes(kindOf(each)) : kindOf(each) !== 'stButton')
    if (field && !last) go(field, data.typing)
    if (last || ++tries > 200) clearInterval(start)
  }, 50)
  // 欄位畫好才去查收盤價，查到就填進價格欄。價格欄只有這裡和使用者會寫：正在打的、自己改過的都不動，換了一檔股票才重填
  let before = '', asked = '', done = '', filled = ''
  dialog.addEventListener('focusin', ({ target }) => { before = target.value })
  const follow = setInterval(() => {
    if (!dialog.isConnected) return clearInterval(follow)
    const { about, looking, price, send } = dialog.closing, input = dialog.querySelector('[data-testid="stNumberInput"] input')
    if (!about || !input || about === done) return
    if (looking) {
      if (asked !== about) send('look', asked = about)
      return
    }
    const here = document.activeElement === input, stock = (text) => text.split(' ')[1] // about 是「表單 代號 日期」
    if (here && input.value !== before) return // 正在打，等離開這格再看
    const own = input.value && +input.value !== +filled && (!done || stock(done) === stock(about))
    done = about
    asked = ''
    if (own) return
    filled = price ?? ''
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, filled)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    press(input, 'Enter') // 和自己打完按 Enter 一樣
    before = input.value
    if (here) input.select()
  }, 50)
  // 下拉清單裡的英文改成中文
  const words = new MutationObserver(() => {
    if (!dialog.isConnected) { // 視窗關了：把鍵盤還給農場，馬上就能走
      words.disconnect()
      return void setTimeout(() => {
        if (!document.querySelector('[role="dialog"]') && !document.activeElement?.matches('input,textarea')) document.querySelector('.farm canvas')?.focus({ preventScroll: true })
      }, 120)
    }
    const text = document.querySelector('[role="option"][data-key="__creatable__"] [data-item-hl]')?.firstChild
    if (text?.nodeValue?.startsWith('Add: ')) text.nodeValue = text.nodeValue.replace('Add: ', '代號：')
  })
  words.observe(document.body, { childList: true, subtree: true, characterData: true })
}
