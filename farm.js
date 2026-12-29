// 日記的像素農場。走路、選取與動畫都在瀏覽器完成；種植、賣出、編輯才通知 Python。
// 操作：方向鍵走路，Z 對話或確定，X 取消。
// data 的 card 是 visuals.py 產生的 HTML，使用者輸入的文字都已跳脫；日記 say 一律以純文字顯示。

const CELL = 44, ROW = 84, YARD = 80 // 一格田的寬、一排田的高、房子前院的高
const GROUND = 54 // 一排之中，韭菜根部的位置
const ROOM = GROUND - 10, SOIL = 16 // 一排原本容得下多高的韭菜；更高的話，那一排就多鋪幾塊土
const WALK = 84 // 每秒走幾個像素
const TILE = 4 // 田的底圖幾排重複一次
const STUB = 4 // 割完留下的根
const REACH = [CELL / 2 + 1, 30, 34] // 離韭菜多近才選得到：左右、從上面、從下面
const CUT = 0.3 // 砍擊動作的第幾秒割斷
const calm = matchMedia('(prefers-reduced-motion: reduce)')

// 換到別頁再回來，人物與韭菜都接續原本的狀態
let world = null
const newWorld = (id) => ({ id, plants: new Map(), sales: [], player: { x: 0, y: YARD - 6, face: 'down', walked: 0 }, chosen: null, armed: false, swing: null, pull: null, fetched: false, focus: null, tasks: [], placed: false })

// 韭菜在動畫第 t 秒的樣子：change 是畫出來的漲跌，rise 是長出來的比例，其餘是正在發生的事
function poseOf(plant, t) {
  const { change, sold, motion } = plant
  const still = { change, rise: 1, stub: sold }
  if (!motion) return still
  const ease = (from, seconds) => 1 - (1 - Math.max(0, Math.min(1, (t - from) / seconds))) ** 2
  const { kind, before } = motion
  if (kind === 'grow') return { change: change * ease(0.9, 0.8), rise: ease(0, 0.8), stub: false, done: t > 1.7 }
  if (kind === 'price') return { ...still, change: before + (change - before) * ease(0, 1.4), tag: t > 0 && t < 1.5, done: t > 1.5 }
  if (kind === 'wait') return { ...still, change: before, stub: false } // 等農夫走過來
  const { hold } = motion
  // harvest：從根部割斷；只賣一部分的會再長回來
  if (t < CUT) return { change: before, rise: 1, stub: false }
  return { change, rise: sold ? 1 : ease(1, 1.3), stub: sold || t < 1, held: t < 1.7 + hold ? t - CUT : null, done: t > 2.6 + hold }
}

// 動畫播到第幾秒；收成割斷的瞬間會停一下
function elapsed({ kind, start, pause }, time) {
  const t = time - start
  return kind !== 'harvest' || t < CUT ? t : Math.max(CUT, t - pause)
}

function mount(scene) {
  const canvas = scene.querySelector('canvas'), bar = scene.querySelector('.bar'), menu = scene.querySelector('.menu')
  const g = canvas.getContext('2d')
  const held = new Set() // 正按著的方向
  let W = 0, H = 0, scale = 3, columns = 1, rows = 3, left = 0, camera = 0, yard = null, yardLit = null, field = null, tall = 0, gaps = [0], night = 0, dusk = null, lights = [], path = null, last = 0, talk = null

  const now = () => performance.now() / 1000
  const plantAt = (plot) => world.plants.get(String(plot))
  // gaps[n]：前 n 排一共加高了多少。每一排的高度跟著那排最高的韭菜走，才不會蓋到上一排的立牌
  const rowTop = (row) => YARD + row * ROW + gaps[Math.min(row, gaps.length - 1)]
  const rowAt = (y) => { // 找出 y 在第幾排
    let low = 0, high = gaps.length - 1
    while (low < high) {
      const middle = (low + high + 1) >> 1
      if (rowTop(middle) <= y) low = middle
      else high = middle - 1
    }
    return y < YARD ? -1 : low
  }
  const cellOf = (plot) => ({ x: left + (plot % columns) * CELL, y: rowTop(Math.floor(plot / columns) + 1) - ROW })
  const spotOf = (plot) => { const c = cellOf(plot); return { x: c.x + 8, y: c.y + GROUND + 3 } } // 站在韭菜左邊，不擋住立牌
  const binAt = () => ({ x: Math.min(W - 17, Math.round(W / 2) + 54), y: YARD - 18 })
  const rackAt = () => ({ x: Math.max(17, Math.round(W / 2) - 54), y: YARD - 18 }) // 掛鐮刀的工具架
  // 農夫離目標夠不夠近；數字是左右、往上、往下各多遠
  const within = (chosen, [side, up, down]) => {
    if (!chosen) return false
    const c = chosen.plot !== undefined ? cellOf(chosen.plot) : null
    const spot = c ? { x: c.x + CELL / 2, y: c.y + GROUND + 2 } : chosen.rack ? rackAt() : binAt(), dy = world.player.y - spot.y
    return Math.abs(world.player.x - spot.x) <= side && dy >= -up && dy <= down
  }
// 畫面顯示哪一個，按 Z 就是跟哪一個互動；拿著鐮刀時，韭菜要站近一點，其他地方留給揮刀
  const near = () => !!world.chosen && (!world.armed || within(world.chosen, world.chosen.plot === undefined ? [28, 0, 24] : [19, 16, 16]))
  const plotAt = (x, y) => {
    const column = Math.floor((x - left) / CELL), row = rowAt(y)
    return column >= 0 && column < columns && row >= 0 && row < rows ? row * columns + column : null
  }

  // ---------- 版面 ----------

  function layout() {
    const old = columns, width = scene.clientWidth, dpr = devicePixelRatio || 1
    if (!width) return
    scale = Math.max(1, Math.floor(Math.min(3, width / (CELL * 3 + 6)) * dpr)) / dpr // 手機也至少放得下三格
    W = Math.floor(width / scale)
    H = Math.floor(Math.max(300, Math.min(620, innerHeight - (width < 700 ? 540 : 320))) / scale)
    columns = Math.floor((W - 4) / CELL)
    const resized = old !== columns
    left = Math.floor((W - columns * CELL) / 2)
    const furthest = Math.max(-1, ...[...world.plants.keys()].map(Number))
    rows = Math.max(4, Math.floor(furthest / columns) + 1 + Math.max(2, Math.ceil(10 / columns))) // 每筆買入用掉一格，後面永遠留著空地
    const extra = Array(rows).fill(0)
    for (const { plot, change, sold, motion } of world.plants.values()) {
      const height = Math.max(sold ? 0 : heightOf(change), motion?.before === undefined ? 0 : heightOf(motion.before)), row = Math.floor(plot / columns)
      extra[row] = Math.max(extra[row], Math.ceil(Math.max(0, height - ROOM) / SOIL) * SOIL)
    }
    const spots = [world.player, path].filter((spot) => spot && spot.y >= YARD).map((spot) => { const row = rowAt(spot.y); return [spot, row, rowTop(row + 1) - spot.y] })
    const before = world.player.y
    gaps = [0]
    for (const more of extra) gaps.push(gaps.at(-1) + more)
    if (yard && !resized) { // 田變高了，農夫和鏡頭跟著移，看起來就還在原地
      for (const [spot, row, up] of spots) spot.y = rowTop(row + 1) - up
      camera += world.player.y - before
    }
    const seen = camera
    canvas.width = W
    canvas.height = H
    canvas.style.width = `${W * scale}px`
    canvas.style.height = `${H * scale}px`
    paintGround()
    const { player } = world
    if (!world.placed) Object.assign(player, { x: Math.round(W / 2) - 4, y: YARD - 5 })
    else if (resized && world.chosen?.plot !== undefined) { // 欄數變了，跟著站到同一格
      path = null
      Object.assign(player, spotOf(world.chosen.plot))
    }
    keepInside()
    camera = resized || !world.placed ? cameraGoal() : Math.max(0, Math.min(tall - H, seen))
  }

  // 前院一張圖，田是四排一組重複鋪；不畫成一整張，田再長也不會超過瀏覽器的圖片大小上限
  function paintGround() {
    const random = dice('grass'), pick = (list) => list[Math.floor(random() * list.length)]
    const tiles = (g, kind, x, y, w, h) => { // 地磚有八種，隨機鋪才看不出重複
      g.save()
      g.beginPath()
      g.rect(x, y, w, h)
      g.clip()
      for (let ty = 0; ty < h; ty += 16) for (let tx = 0; tx < w; tx += 16) drawProp(g, ground, kind + Math.floor(random() * 8), x + tx + 8, y + ty + 16)
      g.restore()
    }
    tall = rowTop(rows) + 10
    const middle = Math.round(W / 2)
    let p = sheet(W, YARD)
    yard = p.canvas
    const lit = sheet(W, YARD), door = [{ ...doorLight(), power: 1 }]
    yardLit = lit.canvas
    const later = []
    const place = (set, name, x, y) => {
      const [middle, bottom] = ART[set === trees ? 'trees' : 'props'].anchor_px, from = shineOn(door, x, y - 12)
      drawProp(p, set, name, x, y)
      later.push(() => { drawProp(lit, set, name, x, y); drawRelief(lit, set[name], Math.round(x) - middle, Math.round(y) - bottom, from) })
    }
    tiles(p, 'grass', 0, 0, W, YARD)
    for (let x = 0, n = 0; x < W; x += 16, n++) drawProp(p, props, n % 3 === 1 ? 'fence2' : 'fence', x + 8, 21)
    for (let n = 0; n < 5; n++) drawProp(p, ground, `step${n % 3}`, middle + (n % 2 ? 3 : -3), YARD - 13 + n * 5) // 門口的踏石
    if (W > 200) {
      const wood = [[-150, 'pine', 52], [-122, 'oak', 60], [-91, 'apple', 57], [97, 'elm', 57], [127, 'oak', 60], [153, 'pine', 53]].filter(([dx]) => Math.abs(dx) < W / 2 - 6)
      for (const [dx, name, y] of wood.sort((a, b) => a[2] - b[2])) {
        drawShadow(p, middle + dx, y - 1, name === 'pine' ? 12 : 17)
        place(trees, name, middle + dx, y)
      }
      place(trees, 'bush', middle - 107, YARD - 9)
      place(trees, 'bush2', middle + 112, YARD - 8)
      place(props, 'can', middle - 73, YARD - 16)
      place(props, 'barrel', middle + 78, YARD - 18)
    }
    drawShadow(p, middle, YARD - 19, 35)
    drawProp(p, props, 'house', middle, YARD - 18)
    lit.drawImage(yard, 0, 0) // 同一個院子，但樹和桶子吃到門燈的光；晚上疊上去
    for (const paint of later) paint()
    for (let n = 0; n < W / 11; n++) {
      const x = 6 + random() * (W - 12)
      if (Math.abs(x - middle) <= 13) continue
      const flower = pick(['daisy', 'daisy', 'tulip', 'bell', 'sun', 'tuft', 'tuft', 'tuft', 'stones', 'mushroom']), y = YARD - 3 - random() * 8
      for (const g of [p, lit]) drawProp(g, ground, flower, x, y)
    }
    p = sheet(W, TILE * ROW)
    field = p.canvas
    tiles(p, 'grass', 0, 0, W, TILE * ROW)
    for (let row = 0; row < TILE; row++) {
      const y = row * ROW, wide = columns * CELL, bottom = y + ROW - 12
      tiles(p, 'soil', left, y + 1, wide, ROW - 13)
      for (let x = 0; x < wide; x++) { // 草蓋住田的邊緣，下緣露出一點土的厚度
        const top = Math.floor(random() * 3), corner = Math.max(0, 3 - x, 4 - wide + x)
        box(p, left + x, y, 1, 1 + top + corner, pick(['#74AE42', '#8BC34F', '#A3D463']))
        box(p, left + x, y + 1 + top + corner, 1, 2, '#5A3823')
        box(p, left + x, bottom - 3 - corner, 1, 2, '#5A3823')
        box(p, left + x, bottom - 1 - corner, 1, 2 + corner, pick(['#5F9A3A', '#74AE42', '#8BC34F']))
      }
      for (let edge = y + 4; edge < bottom - 4; edge++) for (const side of [0, 1]) {
        const deep = Math.floor(random() * 2)
        box(p, side ? left + wide - deep : left, edge, deep, 1, '#74AE42')
        box(p, side ? left + wide - deep - 1 : left + deep, edge, 1, 1, '#5A3823')
      }
      for (let n = 0; n < columns; n++) drawProp(p, ground, 'mound', left + n * CELL + CELL / 2, y + GROUND + 4)
      for (let n = 0; n < W / 26; n++) drawProp(p, ground, pick(['tuft', 'tuft', 'tuft', 'daisy', 'stones', 'bell']), 6 + random() * (W - 12), y + ROW - 1 - random() * 3)
    }
  }

  function drawGround(top, indoor) {
    const end = rowTop(rows), cut = SOIL + 2 // 每排從這裡切開，中間補上土
    if (top < YARD) {
      g.drawImage(yard, 0, 0)
      g.globalAlpha = indoor
      g.drawImage(yardLit, 0, 0)
      g.globalAlpha = 1
    }
    for (let row = Math.max(0, rowAt(top)); row < rows && rowTop(row) < top + H; row++) {
      const y = rowTop(row), gap = gaps[row + 1] - gaps[row], piece = (n, from, high, to) => g.drawImage(field, 0, (n % TILE) * ROW + from, W, high, 0, to, W, high)
      piece(row, 0, cut, y)
      for (let more = 0; more < gap; more += SOIL) piece(row + 1 + more / SOIL, cut, SOIL, y + cut + more)
      piece(row, cut, ROW - cut, y + cut + gap)
    }
    if (top + H > end) { // 最後一排下面是草地
      g.fillStyle = '#8BC34F'
      g.fillRect(0, end, W, top + H - end)
    }
  }

  // 剛打開還沒走動時，至少讓第一排的立牌都看得到，但農夫也要在畫面裡
  const cameraGoal = () => {
    const { player, placed } = world, first = placed ? 0 : Math.min(player.y - 36, rowTop(1) - 6 - H)
    return Math.max(0, Math.min(tall - H, Math.max(first, player.y - H * 0.68)))
  }
  function keepInside() {
    const { player } = world
    player.x = Math.max(8, Math.min(W - 8, player.x))
    player.y = Math.max(YARD - 14, Math.min(tall - 3, player.y))
  }

  // ---------- 選取 ----------

  const planted = () => [...world.plants.values()].sort((a, b) => a.plot - b.plot)
  const saleIndex = () => world.sales.findIndex((sale) => sale.key === world.chosen?.sale)

  const item = () => { const { chosen } = world; return chosen && (chosen.sale ? world.sales[saleIndex()] : plantAt(chosen.plot)) }
  const card = bar.querySelector('.card'), line = bar.querySelector('.line')

  function choose(chosen) {
    world.chosen = chosen
    const it = item()
    card.innerHTML = it ? it.card : chosen?.bin ? world.bin : chosen?.rack ? `<div class="who"><b>工具架</b></div><div>${world.armed ? '按 <kbd>Z</kbd> 把鐮刀掛回去。離開這裡按 <kbd>Z</kbd> 是揮刀。' : '按 <kbd>Z</kbd> 拿鐮刀。'}</div>` : chosen ? `<div class="who"><b>空地</b></div><div>${world.armed ? '按 <kbd>Z</kbd> 揮刀。要種東西，先把鐮刀掛回房子左邊的工具架。' : '還沒種東西。'}</div>`
      : '<div class="who"><b>歡迎回來</b></div><div>方向鍵走路，<kbd>Z</kbd> 對話或確定，<kbd>X</kbd> 取消。走近韭菜或空地，就會顯示那一格。</div>'
    bar.classList.toggle('ready', !!chosen)
  }

  // ---------- 對話 ----------

  const recalled = ({ words }) => words || '……（沒有寫下想法）'
  const spoken = (say) => say ? `「${say}」` : '……（那天沒有寫下想法）'

  function open() {
    if (world.tasks.length || !world.chosen) return
    if (world.chosen.bin || world.chosen.sale) return openBin(world.chosen.sale)
    held.clear()
    const it = item()
    const choices = world.chosen.rack ? [['tool', world.armed ? '掛回去' : '拿起鐮刀'], ['close', '先不要']] : !it ? [['new', '種韭菜'], ['close', '先不要']] : [
      it.sell && ['sell', '割韭菜'], it.pull && ['pull', '拔掉根'],
      ['edit', it.say ? '改寫這句話' : '補寫一句話'], ['close', '離開']].filter(Boolean)
    talk = { text: world.chosen.rack ? world.armed ? '要把鐮刀掛回去嗎？' : '磨得很利。要拿起鐮刀嗎？' : !it ? '這塊地還空著，要種韭菜嗎？' : spoken(it.say), start: now(), typed: -1, choices, at: 0, open: false }
    show(calm.matches)
  }

  function show(all) {
    menu.replaceChildren(...talk.choices.map(([name, label, row]) => Object.assign(document.createElement('button'), row ? { innerHTML: row } : { textContent: label }, { name, tabIndex: -1 })))
    menu.classList.toggle('list', !!talk.list)
    menu.style.maxHeight = talk.list ? `${canvas.clientHeight - 24}px` : ''
    menu.hidden = true
    bar.classList.add('talking')
    type(all)
  }

  // 收成箱：最新的在最上面，移到哪一筆，下面就顯示那一筆
  function openBin(key) {
    if (!world.sales.length) return
    held.clear()
    const rows = [...world.sales].reverse()
    talk = { list: true, text: '', typed: -1, choices: [...rows.map((sale) => [`see ${sale.key}`, '', sale.row]), ['close', '離開']], at: Math.max(0, rows.findIndex((sale) => sale.key === key)), open: false }
    show(true)
  }

  // 從清單選了一筆
  function openSale(key) {
    choose({ sale: key })
    const { say, remove } = item()
    talk = { sale: true, text: recalled(item()), typed: -1, choices: [['edit', say ? '改寫收成時的話' : '補寫收成時的話'], remove.length && ['remove', '刪除'], ['list', '回清單'], ['close', '離開']].filter(Boolean), at: 0, open: false }
    show(true)
  }

  // 刪除前再問一次；先停在「先不要」，連按 Z 才不會誤刪
  function askRemove() {
    talk = { sale: true, asking: true, text: item().remove.length > 1 ? '整株刪除就找不回來了。要怎麼做？' : '這株還有一部分在田裡，只能把割下的放回去。', typed: -1, choices: [['keep', '先不要'], ...item().remove], at: 0, open: false }
    show(true)
  }

  // X：從一筆回到清單，從清單離開
  function cancel() {
    if (talk?.asking) return openSale(world.chosen.sale)
    if (talk?.sale) return openBin(world.chosen.sale)
    close()
    if (world.chosen?.sale) choose({ bin: true })
  }

  function close() {
    talk = null
    menu.hidden = true
    bar.classList.remove('talking')
  }

  // 一個字一個字出現，說完才跳出選項
  function type(all) {
    if (!talk || talk.open) return
    const letters = [...talk.text], count = all ? letters.length : Math.min(letters.length, Math.floor((now() - talk.start) * 32))
    if (count !== talk.typed) {
      talk.typed = count
      line.firstElementChild.textContent = letters.slice(0, count).join('')
      line.lastElementChild.textContent = letters.slice(count).join('')
    }
    if (count === letters.length) {
      talk.open = true
      menu.hidden = false
      pointAt(talk.at)
    }
  }

  function pointAt(at, quiet) {
    talk.at = (at + talk.choices.length) % talk.choices.length
    menu.querySelector('.on')?.classList.remove('on')
    menu.children[talk.at].classList.add('on')
    if (!talk.list) return
    const key = talk.choices[talk.at][0].slice(4), leaving = talk.choices[talk.at][0] === 'close'
    choose(leaving ? { bin: true } : { sale: key })
    line.firstElementChild.textContent = leaving ? '' : recalled(item())
    if (!leaving && quiet !== true) menu.children[talk.at].scrollIntoView({ block: 'nearest' })
  }

  // 對話中的方向鍵：上下移動，清單裡左右一次跳八筆
  function steer(way) {
    if (!talk.open) return
    if (way === 'up' || way === 'down') pointAt(talk.at + (way === 'down' ? 1 : -1))
    else if (talk.list) pointAt(Math.max(0, Math.min(talk.choices.length - 1, talk.at + (way === 'right' ? 8 : -8))))
  }

  function decide(name) {
    const { chosen } = world
    if (name.startsWith('see ')) return openSale(name.slice(4))
    if (name === 'list') return openBin(chosen.sale)
    if (name === 'remove') return askRemove()
    if (name === 'keep') return openSale(chosen.sale)
    if (talk.asking) { // 刪完回到清單，可以接著刪下一筆
      view.send({ name, key: chosen.sale, mark: item().mark })
      return openBin()
    }
    close()
    if (name === 'close') {
      if (chosen.sale) choose({ bin: true })
    } else if (name === 'tool') {
      world.armed = !world.armed
      choose({ rack: true })
    } else if (name === 'pull') startPull(chosen.plot)
    else view.send({ name, key: chosen.sale ?? String(chosen.plot), plot: chosen.plot ?? null })
  }

  // 手上有鐮刀，旁邊又沒有韭菜、工具架或收成箱：揮刀
  const canSwing = () => world.armed && !world.tasks.length && !(near() && (world.chosen.plot === undefined || plantAt(world.chosen.plot)))

  function confirm() {
    if (world.pull) return
    if (world.swing) return void (world.swing.next = true)
    const { combo } = world, chained = world.armed && combo && now() < combo.until // 踏到韭菜旁邊時，連按也不會誤開對話
    if (!talk && (canSwing() || chained)) {
      world.placed = true
      path = null
      const dx = held.has('right') - held.has('left'), dy = held.has('down') - held.has('up')
      if (dx || dy) world.player.face = faceOf(dx, dy)
      world.swing = { n: chained ? combo.n : 0, start: now() }
      return
    }
    if (!talk) {
      if (!near()) return
      if (world.chosen?.plot !== undefined && !world.tasks.length) walkTo(spotOf(world.chosen.plot), () => { world.player.face = 'right' }) // 站到旁邊，不擋住韭菜
      open()
    }
    else if (!talk.open) type(true)
    else decide(talk.choices[talk.at][0])
  }

  // 拔根：站好位置、彎腰拔起來，拔出來那一刻格子就空了
  function startPull(plot) {
    walkTo(spotOf(plot), () => {
      world.player.face = 'right'
      world.pull = { key: String(plot), plot, start: calm.matches ? -9 : now() }
    })
  }

  function pulling(time) {
    const { pull } = world
    if (!pull) return
    if (time - pull.start >= OUT) world.plants.delete(pull.key)
    if (time - pull.start < PULL) return
    world.pull = null
    choose({ plot: pull.plot })
    view.send({ name: 'pull', key: pull.key, plot: pull.plot })
  }

  function walkTo(spot, arrive) {
    const { player } = world
    if (calm.matches) {
      Object.assign(player, spot)
      path = null
      arrive?.()
    } else path = { ...spot, arrive, speed: Math.max(WALK * 1.5, Math.hypot(spot.x - player.x, spot.y - player.y) / 0.8) }
  }

  function visit(plot) {
    world.placed = true
    close()
    choose({ plot })
    walkTo(spotOf(plot), () => { world.player.face = 'right' })
  }

  // ---------- 操作 ----------

  const KEYS = { ArrowLeft: 'left', a: 'left', ArrowRight: 'right', d: 'right', ArrowUp: 'up', w: 'up', ArrowDown: 'down', s: 'down' }
  const busy = () => document.querySelector('[role="dialog"]')
  function keydown(event) {
    world.running = event.shiftKey
    if (busy() || event.metaKey || event.ctrlKey || event.altKey) return
    const active = document.activeElement
    if (active?.matches('input, textarea, [contenteditable]')) return
    const button = active?.matches('button, summary, a') // 焦點還在上方標籤時，Enter 和空白鍵照常按那個標籤，其他鍵都給農場
    if (button && (event.key === ' ' || event.key === 'Enter')) return
    const way = KEYS[event.key.length === 1 ? event.key.toLowerCase() : event.key]
    if (way) {
      if (!talk) held.add(way)
      else steer(way)
    } else if (event.code === 'KeyZ' /* 看按鍵位置，注音輸入法開著也有效 */ || event.key === ' ' || event.key === 'Enter') { if (!event.repeat) confirm() }
    else if (event.code === 'KeyX' && talk) cancel()
    else return
    event.preventDefault()
    event.stopPropagation()
    if (active !== canvas) canvas.focus({ preventScroll: true })
  }
  const keyup = (event) => {
    world.running = event.shiftKey
    held.delete(KEYS[event.key.length === 1 ? event.key.toLowerCase() : event.key])
  }
  const release = () => held.clear()
  addEventListener('keydown', keydown, true) // 比標籤自己的方向鍵早收到
  addEventListener('keyup', keyup)
  addEventListener('blur', release)
  addEventListener('pointerup', release)
  addEventListener('pointercancel', release)

  scene.querySelector('.pad').onpointerdown = (event) => { // 手機的方向鍵與 Z、X
    const way = event.target.closest('button')?.dataset.way
    if (!way) return
    event.preventDefault()
    if (busy()) return
    if (way === 'z') confirm()
    else if (way === 'x') cancel()
    else if (!talk) held.add(way)
    else steer(way)
  }

  // ---------- 資料更新 ----------

  function update(data) {
    if (!world || world.id !== data.farm) world = newWorld(data.farm)
    const time = now(), first = !world.plants.size
    const seen = new Set(data.plants.map((plant) => plant.key))
    const focus = data.focus && data.focus.id !== world.focus ? data.focus : null
    if (focus) world.focus = focus.id
    const moved = [], cut = []
    for (const key of world.plants.keys()) if (!seen.has(key) && world.pull?.key !== key) world.plants.delete(key)
    data.plants.forEach((plant, n) => {
      const old = world.plants.get(plant.key), waiting = plant.change === null
      if (waiting) { // 這次沒有股價：維持原來的樣子，沒見過的先用基本高度
        const same = old?.symbol === plant.symbol && old.day === plant.day
        plant = { ...plant, waiting: same ? old.waiting : true, change: same ? old.change : 0, sold: same ? old.sold : plant.sold }
      }
      let motion = old?.motion ?? null
      if (!old || old.waiting && !waiting || old.sold && !plant.sold) motion = plant.sold ? null : { kind: 'grow', start: time + (first ? Math.min(n, 14) * 0.08 : 0.2) }
      else if (plant.sold && !old.sold || focus?.cut && focus.key === plant.key) {
        motion = { kind: 'wait', start: time, before: old.change }
        cut.push(plant.key)
      } else if (!plant.sold && Math.abs(plant.change - old.change) >= 0.001 && motion?.kind !== 'wait') {
        motion = { kind: 'price', start: time, before: old.change }
        moved.push(motion)
      }
      if (calm.matches) motion = null
      world.plants.set(plant.key, { ...plant, motion })
    })
    // 股價有變的，由左到右一次動一株
    moved.forEach((motion, n) => { motion.start = time + n * Math.min(1.5, 20 / moved.length) })
    world.sales = data.sales
    world.bin = data.bin
    if (!calm.matches) world.tasks.push(...cut.sort((a, b) => (b === focus?.key) - (a === focus?.key)))
    layout()
    if (focus && world.plants.has(focus.key)) {
      close()
      visit(Number(focus.key))
      if (cut.length) path = null // 收成由 work 接手
    } else {
      const { chosen } = world
      const gone = chosen?.sale && saleIndex() < 0, listed = talk?.list && talk.choices.length !== world.sales.length + 1
      if (talk && !talk.list && !item() && !['new', 'tool'].includes(talk.choices[0][0])) close()
      choose(gone || chosen?.bin ? world.sales.length ? { bin: true } : null : chosen)
      if (listed) world.sales.length ? openBin(chosen.sale) : close()
    }
  }

  // 收成：手上沒有鐮刀就先去工具架拿，再走到韭菜旁，一株一株割
  function work(time) {
    const plant = world.plants.get(world.tasks[0]), { player } = world
    if (!plant) return void world.tasks.shift()
    if (path || time < world.pause) return
    if (plant.motion?.kind === 'wait') {
      if (!world.armed) {
        const rack = rackAt()
        return walkTo({ x: rack.x + 12, y: rack.y + 9 }, () => { // 站旁邊，看得到架上的鐮刀
          player.face = 'up-left'
          world.armed = world.fetched = true
          world.pause = now() + 0.3
        })
      }
      const { x, y } = cellOf(plant.plot)
      walkTo({ x: x + 2, y: y + GROUND + 3 }, () => { // 站遠一點，刀刃剛好勾到根部
        player.face = 'right'
        const { before } = plant.motion, tier = tierOf(plant.sold ? plant.change : before) // 賣完的看實際賺賠
        plant.motion = { kind: 'harvest', start: now(), before, tier, pause: PAUSE[tier], hold: LONGER[tier] }
      })
    } else if (!plant.motion || elapsed(plant.motion, time) >= 1.8 + (plant.motion.hold ?? 0)) {
      world.tasks.shift()
      if (world.tasks.length || !world.fetched) return
      world.fetched = false // 自己去拿的就自己掛回去；途中按方向鍵可以留著用
      const rack = rackAt()
      world.pause = now() + 0.6
      world.back = { x: rack.x + 12, y: rack.y + 9 }
    }
  }

  function move(seconds, time) {
    const { player } = world
    if (busy()) held.clear()
    if (world.tasks.length || talk) held.clear()
    if (world.tasks.length) work(time)
    pulling(time)
    if (world.pull) return held.clear()
    const { swing } = world
    if (swing) {
      const t = time - swing.start, last = swing.n === HITS.length - 1, whole = hitTime(swing.n)
      const step = stepAt(swing.n, t) - (swing.moved || 0), angle = FACES.indexOf(player.face) * Math.PI / 4
      player.x += Math.cos(angle) * step
      player.y += Math.sin(angle) * step
      swing.moved = (swing.moved || 0) + step
      keepInside()
      const steer = () => { const dx = held.has('right') - held.has('left'), dy = held.has('down') - held.has('up'); if (dx || dy) player.face = faceOf(dx, dy) }
      if (swing.next && !last && t >= whole * 0.75) { // 先按好的下一刀提早接上，還可以轉向
        steer()
        world.swing = { n: swing.n + 1, start: time }
      } else if (t >= whole || held.size && !swing.next && t >= whole * 0.6) { // 收刀時按方向鍵就直接走
        world.swing = null
        world.combo = { n: last ? 0 : swing.n + 1, until: time + 0.3 } // 慢半拍再按，連擊也不會斷
        lookAround()
      }
      if (world.swing) {
        player.walked = 0
        return
      }
    }
    if (world.back && !world.tasks.length) {
      if (held.size || talk || path) world.back = null
      else if (time > world.pause) {
        walkTo(world.back, () => {
          player.face = 'up-left'
          world.armed = false
        })
        world.back = null
      }
    }
    let dx = held.has('right') - held.has('left'), dy = held.has('down') - held.has('up'), distance = WALK * seconds
    const manual = dx || dy
    if (manual && world.running) distance *= 1.8
    if (manual) { path = null; world.placed = true }
    else if (path) {
      dx = path.x - player.x
      dy = path.y - player.y
      distance = path.speed * seconds
      if (Math.hypot(dx, dy) <= distance) {
        const { x, y, arrive } = path
        path = null
        Object.assign(player, { x, y, walked: 0 })
        arrive?.()
        return
      }
    } else { player.walked = 0; return }
    const length = Math.hypot(dx, dy)
    player.x += dx / length * distance
    player.y += dy / length * distance
    player.walked += distance
    const face = faceOf(dx, dy)
    // 斜走放開按鍵時，兩個鍵不會同時放開；等一下再轉，才能停在斜的方向
    if (face !== player.face && manual && player.face.includes('-') && !face.includes('-') && time - player.turned < 0.08) return keepInside()
    player.face = face
    if (face.includes('-') || !manual) player.turned = time
    keepInside()
    if (manual) lookAround()
  }

  // 看最近的韭菜、工具架或收成箱；已經在看的多留一點距離，站在交界才不會來回跳
  function lookAround() {
    const { player, chosen } = world
    if (within({ rack: true }, [28, 0, 24])) { if (!chosen?.rack) choose({ rack: true }) }
    else if (world.sales.length && within({ bin: true }, [28, 0, 24])) { if (!chosen?.bin) choose({ bin: true }) }
    else if (!(chosen?.plot !== undefined && within(chosen, REACH.map((far) => far + 3)))) {
      const plot = plotAt(Math.max(left, Math.min(left + columns * CELL - 1, player.x)), Math.max(YARD, player.y - GROUND - 2 + ROW / 2)), next = plot === null ? null : { plot }
      if (next && within(next, REACH)) choose(next)
      else if (chosen) choose(null) // 離太遠就什麼都不選，有顯示的一定能按 Z
    }
  }

  // ---------- 畫面 ----------

  function drawPlate(plant, x, y) {
    const text = plant.symbol.slice(0, 6), wide = Math.max(text.length * 6 + 5, 30), half = Math.round(wide / 2)
    const on = world.chosen?.plot === plant.plot
    box(g, x - 1, y + 18, 3, 3, '#5F3D26')
    box(g, x - half, y, wide, 18, '#3A2417')
    box(g, x - half + 1, y + 1, wide - 2, 16, on ? '#FFD65C' : plant.sold ? '#D5C7A6' : '#F8EFD2')
    write(g, text, x - Math.round((text.length * 6 - 1) / 2), y + 2, '#2A170C')
    write(g, plant.date, x - Math.round((plant.date.length * 4 - 1) / 2), y + 11, '#5B3D28', SMALL)
  }

  function drawPlant(plant, time) {
    const cell = cellOf(plant.plot), x = cell.x + CELL / 2, y = cell.y + GROUND
    const t = plant.motion ? elapsed(plant.motion, time) : 0
    if (world.pull?.key === plant.key && time > world.pull.start) return drawPlate(plant, x, y + 4) // 根畫在農夫手上
    const pose = poseOf(plant, t)
    if (pose.done) plant.motion = null
    if (y + 30 < camera || y - Math.max(heightOf(plant.change), heightOf(plant.motion?.before ?? 0)) - 40 > camera + H) return
    const sway = calm.matches ? 0 : Math.round(Math.sin(time * 1.3 + plant.plot * 1.7) * 0.9)
    const height = heightOf(pose.change), full = Math.round(height * pose.rise)
    const from = shineOn(lights, x, y - Math.min(24, full / 2))
    if (!pose.stub && full > 6) drawLeekShadow(g, x, y, full, night, from)
    if (pose.stub) drawLeek(g, plant.key, BASE, 0, 0, night, 0, BASE - STUB, 40, STUB, x - 20, y - STUB, 40, STUB)
    else if (full > 0) {
      // 跌了慢慢枯萎，漲了長得茂盛
      drawLeek(g, plant.key, full, sway, healthOf(pose.change), night, x - 20, y - full)
      drawRelief(g, leek(plant.key, full, sway, healthOf(pose.change)), x - 20, y - full, from)
    }
    if (!pose.stub) for (let dx = -14; dx < 15; dx += 5) box(g, x + dx, y - BASE, 3, 1, '#FFF6D8') // 成本線
    drawPlate(plant, x, y + 4)
    if (pose.tag) {
      const change = (1 + plant.change) / (1 + plant.motion.before) - 1
      const text = `${change >= 0 ? '+' : '-'}${Math.abs(change * 100).toFixed(1)}%`, wide = text.length * 4 + 5
      const top = Math.max(Math.round(camera) + 3, y - Math.max(BASE, heightOf(plant.change), heightOf(plant.motion.before)) - 13 - Math.min(3, t * 6)) // 高過畫面就貼著上緣
      box(g, x - wide / 2, top, wide, 9, change >= 0 ? '#C5281C' : '#17733A')
      write(g, text, Math.round(x - wide / 2) + 3, top + 2, '#FFFFFF', SMALL)
    }
  }

  // 豐收時農夫跳起來：越好跳越多下
  function hopOf(motion, time) {
    if (motion?.kind !== 'harvest' || motion.tier < 2) return 0
    const t = elapsed(motion, time) - 0.8, hops = [0, 0, 1, 2, 4][motion.tier]
    return t > 0 && t < hops * 0.42 ? Math.round(Math.sin(t % 0.42 / 0.42 * Math.PI) * (motion.tier > 2 ? 9 : 6)) : 0
  }

  function drawFeast(plant, time) { // 收成的特效與漲幅
    const { motion } = plant ?? {}
    if (motion?.kind !== 'harvest') return
    const t = elapsed(motion, time) - CUT, cell = cellOf(plant.plot), { x, y } = world.player
    if (t < 0) return
    drawHarvest(g, motion.tier, t, cell.x + CELL / 2, cell.y + GROUND, heightOf(motion.before), x, y, plant.key)
    if (motion.tier < 3 || t < 0.5 || t > 1.4 + motion.hold) return
    const gain = plant.sold ? plant.change : motion.before, text = `+${Math.round(gain * 100)}%`, wide = text.length * 6 + 7
    const rise = Math.round(Math.min(1, (t - 0.5) / 0.15) * 6), left = Math.max(2, Math.min(W - wide - 2, Math.round(x - wide / 2) + 22)), top = Math.max(Math.round(camera) + 3, Math.round(y) - 46 - rise)
    box(g, left, top, wide, 13, '#8A5414')
    box(g, left + 1, top + 1, wide - 2, 11, motion.tier > 3 && t % 0.3 < 0.15 ? '#FFF3B8' : '#FFD65C')
    write(g, text, left + 4, top + 3, '#5A2D0C')
  }

  function drawHeld(plant, time) { // 收成：把割下的韭菜舉到頭上
    if (plant?.motion?.kind !== 'harvest') return
    const { tier, hold } = plant.motion, { held: t } = poseOf(plant, elapsed(plant.motion, time))
    if (t == null || !tier && t > 0.12) return // 賠錢的一割就散成枯葉
    const cell = cellOf(plant.plot), height = heightOf(plant.motion.before), lift = Math.max(0, Math.min(1, (t - 0.15) / 0.3))
    const from = { x: cell.x + CELL / 2, y: cell.y + GROUND - STUB }, to = { x: world.player.x - 7, y: world.player.y - 20 - hopOf(plant.motion, time) } // 舉起的那隻手
    g.globalAlpha = Math.min(1, (1.35 + hold - t) * 4)
    if (height > STUB) drawLeek(g, plant.key, height, 0, healthOf(plant.motion.before), night, 0, 0, 40, height - STUB, Math.round(from.x + (to.x - from.x) * lift) - 20, Math.round(from.y + (to.y - from.y) * lift - Math.sin(lift * 3.14) * 8) - height + STUB, 40, height - STUB)
    g.globalAlpha = 1
  }

  function draw(time) {
    const { player, chosen } = world
    const goal = cameraGoal()
    camera = calm.matches || Math.abs(goal - camera) < 0.5 ? goal : camera + (goal - camera) * 0.12
    const top = Math.round(camera)
    g.imageSmoothingEnabled = false
    g.setTransform(1, 0, 0, 1, 0, -top)
    // 天色跟著使用者的時鐘走
    const clock = new Date(), hour = clock.getHours() + clock.getMinutes() / 60 + clock.getSeconds() / 3600, { base, soft, dark } = skyAt(hour), indoor = lampGlow(hour, 0)
    night = dark
    const lamps = lampsIn(top, hour)
    lights = lightsOf(lamps, time, indoor)
    drawGround(top, indoor)
    const bin = binAt(), rack = rackAt()
    drawBin(g, bin.x, bin.y, world.sales.length, shineOn(lights, bin.x, bin.y - 8))
    drawRack(g, rack.x, rack.y, !world.armed, shineOn(lights, rack.x, rack.y - 10))
    tint(base, top, '#FFF4DE')
    drawWindows(indoor)
    if (chosen?.bin || chosen?.sale) for (const dx of [-18, 16]) { box(g, bin.x + dx, bin.y - 24, 3, 1, '#FFD65C'); box(g, bin.x + dx + (dx > 0 ? 2 : 0), bin.y - 24, 1, 4, '#FFD65C') }
    if (chosen?.plot !== undefined && !plantAt(chosen.plot) && !world.pull) { // 選中的空地
      const c = cellOf(chosen.plot), x = c.x + CELL / 2, y = c.y + GROUND
      for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
        box(g, x + sx * 15 - (sx > 0 ? 4 : 0), y - 4 + sy * 10, 4, 1, '#FFD65C')
        box(g, x + sx * 15 - (sx > 0 ? 1 : 0), y - 4 + sy * 10 - (sy > 0 ? 3 : 0), 1, 4, '#FFD65C')
      }
      box(g, x - 3, y - 6, 7, 1, '#FFF6D8')
      box(g, x, y - 9, 1, 7, '#FFF6D8')
    }
    const job = world.plants.get(world.tasks[0])?.motion, since = job ? elapsed(job, time) : 0, hop = hopOf(job, time)
    const chopping = job?.kind === 'harvest' && since < 0.7
    const pose = job?.kind === 'harvest' && !chopping && job.tier && since < 1.7 + job.hold ? 'cheer' : null
    if (pose === 'cheer') player.face = 'down'
    let drawn = false, hung = 0
    const hang = (before) => { while (hung < lamps.length && lamps[hung].y <= before) drawLamp(lamps[hung++]) }
    const farmer = () => {
      drawn = true
      const { swing } = world
      const from = shineOn(lights, player.x, player.y - 12)
      drawLantern(indoor)
      if (chopping) drawChop(g, player.x, player.y, since, from)
      else if (world.pull) drawPull(g, player.x, player.y, time - world.pull.start, from)
      else if (swing) drawCombo(g, player.x, player.y, player.face, swing.n, Math.min(time - swing.start, hitTime(swing.n) - 0.001), from)
      else drawFarmer(g, player.x, player.y - hop, player.face, player.walked ? 1 + Math.floor(player.walked / 6) : 0, calm.matches ? 1 : time, pose, world.armed, from)
    }
    for (const plant of planted()) { // 由遠到近：提燈、農夫、韭菜依前後順序疊
      const { y } = cellOf(plant.plot)
      if (!drawn && y + GROUND > player.y) { hang(player.y); farmer() }
      hang(y + GROUND)
      drawPlant(plant, time)
    }
    if (!drawn) { hang(player.y); farmer() }
    hang(Infinity)
    drawHeld(world.plants.get(world.tasks[0]), time)
    drawFeast(world.plants.get(world.tasks[0]), time)
    tint(soft, top, '#FFEFCF')
    drawFireflies(time, dark)
    if (chosen && !talk && !world.tasks.length && near() && !canSwing() && !world.swing && !world.pull) drawPrompt()
    type()
  }

  // 把畫面乘上夜色；有燈的地方留著原本的顏色，再偏暖一點
  function tint(color, top, warm) {
    if (color === 'rgb(255,255,255)') return
    if (dusk?.canvas.width !== W || dusk.canvas.height !== H) dusk = sheet(W, H)
    box(dusk, 0, 0, W, H, color)
    for (const { x, y, radius, power } of lights) {
      const pool = lightPool(radius, warm)
      dusk.globalAlpha = power
      dusk.drawImage(pool, Math.round(x) - radius, Math.round(y - top - pool.height / 2))
    }
    dusk.globalAlpha = 1
    g.globalCompositeOperation = 'multiply'
    g.drawImage(dusk.canvas, 0, top)
    g.globalCompositeOperation = 'source-over'
  }

  // 燈柱立在每排田的兩頭、走道的草地上，燈伸向田裡
  function lampsIn(top, hour) {
    const lamps = []
    for (let row = Math.max(0, rowAt(top)); row < rows && rowTop(row) < top + H; row++) {
      for (const side of [1, -1]) lamps.push({ x: side > 0 ? Math.max(4, left - 3) : Math.min(W - 5, W - left + 2), y: rowTop(row + 1) - 3, side, glow: lampGlow(hour, row * 2 + (side > 0 ? 1 : 2)) })
    }
    return lamps
  }

  function drawLit(art, name, x, y, glow) {
    const flip = name === 'left' ? '<' : ''
    g.drawImage(art[`off${flip}`], x, y)
    if (!glow) return
    g.globalAlpha = glow
    g.drawImage(art[`on${flip}`], x, y)
    g.globalAlpha = 1
  }

  function drawLamp({ x, y, side, glow }) {
    const [middle, bottom] = ART.lamp.anchor_px
    drawLit(lamp, side < 0 ? 'left' : '', x - (side < 0 ? ART.lamp.canvas[0] - 1 - middle : middle), y - bottom, glow)
  }

  // 農夫晚上自己提燈，拿在沒有握刀的那隻手
  const handOf = ({ x, y, face }) => ({ x: Math.round(x) + (face.includes('left') || face === 'up' ? 8 : -8), y: Math.round(y) - 1 })
  function drawLantern(glow) {
    if (!glow) return
    const { x, y } = handOf(world.player), [middle, bottom] = ART.lantern.anchor_px
    g.globalAlpha = glow
    g.drawImage(lantern.on, x - middle, y - bottom)
    g.globalAlpha = 1
  }

  // 光源：(x, y) 是地上光圈的中心，lamp 是燈本身的高度，用來算從哪個方向照過來
  const doorLight = () => ({ x: Math.round(W / 2), y: YARD - 10, lamp: YARD - 40, radius: 84 })
  function lightsOf(lamps, time, indoor) {
    const flicker = (n) => calm.matches ? 1 : 0.97 + Math.sin(time * 1.3 + n * 1.7) * 0.03, hand = handOf(world.player)
    return [
      ...lamps.map(({ x, y, side, glow }, n) => ({ x: x + side * 7, y: y - 8, lamp: y - 33, radius: 104, power: glow * 0.85 * flicker(n) })),
      { ...doorLight(), power: indoor * 0.8 },
      { x: hand.x, y: hand.y - 2, lamp: hand.y - 5, radius: 66, power: indoor * 0.8 * flicker(9) },
    ].filter(({ power }) => power)
  }

  function drawWindows(dark) { // 門燈與窗戶，天黑才亮
    const house = Math.round(W / 2) - 34, y = YARD - 18 - 56 + 34
    drawLit(lantern, '', house + 31, y - 9, dark)
    if (!dark) return
    for (const dx of [11, 49]) {
      for (const [grow, alpha] of [[9, 0.1], [5, 0.14], [2, 0.18]]) {
        g.globalAlpha = alpha * dark
        box(g, house + dx - grow, y - grow, 8 + grow * 2, 7 + grow * 2, '#FFD980')
      }
      g.globalAlpha = dark
      box(g, house + dx, y, 3, 7, '#FFE9A3')
      box(g, house + dx + 4, y, 4, 7, '#FFDA7C')
    }
    g.globalAlpha = 1
  }

  function drawFireflies(time, dark) {
    if (!dark) return
    const drift = calm.matches ? 0 : time
    for (let n = 0; n < W / 22; n++) {
      const x = (n * 71 + Math.sin(drift * 0.35 + n * 2.1) * 16 + W) % W, home = 24 + (n * 47) % 376
      const fly = home + Math.max(0, Math.ceil((camera - home) / 376)) * 376 + Math.cos(drift * 0.5 + n) * 9 // 每隔一段重複，田再長也看得到
      const glow = dark * (calm.matches ? 0.8 : Math.max(0, Math.sin(drift * 1.4 + n * 1.9)))
      g.globalAlpha = glow * 0.25
      box(g, x - 1, fly - 1, 3, 3, '#E9FF8A')
      g.globalAlpha = glow
      box(g, x, fly, 1, 1, '#F8FFC4')
    }
    g.globalAlpha = 1
  }

  function drawPrompt() { // 農夫頭上的 Z：一直跟著農夫，換目標也不會跳
    const { chosen, player } = world
    if (plantAt(chosen.plot)?.motion) return
    const x = Math.round(player.x), y = Math.max(Math.round(camera) + 3, Math.round(player.y) - 42)
    box(g, x - 5, y, 11, 11, '#3A2417')
    box(g, x - 4, y + 1, 9, 9, '#FFFFFF')
    box(g, x - 1, y + 11, 3, 1, '#3A2417')
    box(g, x, y + 12, 1, 1, '#3A2417')
    write(g, 'Z', x - 2, y + 2, '#2F5FA8')
  }

  const observer = new ResizeObserver(() => { if (scene.clientWidth !== view.width) { view.width = scene.clientWidth; layout() } })
  function frame(stamp) {
    if (!scene.isConnected) { // 換頁後停止，並移除監聽
      observer.disconnect()
      removeEventListener('keydown', keydown, true)
      removeEventListener('keyup', keyup)
      for (const name of ['blur', 'pointerup', 'pointercancel']) removeEventListener(name, release)
      return
    }
    const time = stamp / 1000
    if (yard) {
      move(Math.min(0.05, time - last), time)
      draw(time)
    }
    last = time
    requestAnimationFrame(frame)
  }

  const view = {
    update, width: scene.clientWidth, send: null, world: () => world,
    // 某一格在畫面上的位置（瀏覽器座標）
    rack: () => { const k = rackAt(), r = canvas.getBoundingClientRect(); return { x: r.left + k.x * scale, y: r.top + (k.y - 8 - camera) * scale } },
    where: (plot) => { const c = cellOf(plot), r = canvas.getBoundingClientRect(); return { x: r.left + (c.x + CELL / 2) * scale, y: r.top + (c.y + GROUND - camera) * scale, scale } },
    bin: () => { const b = binAt(), r = canvas.getBoundingClientRect(); return { x: r.left + b.x * scale, y: r.top + (b.y - 8 - camera) * scale } },
    grid: () => ({ columns, rows, W, H, scale, tall }),
    ground: (plot) => cellOf(plot).y + GROUND,
  }
  observer.observe(scene)
  requestAnimationFrame(frame)
  if (!busy()) canvas.focus({ preventScroll: true })
  return view
}

export default function ({ data, parentElement, setTriggerValue }) {
  const scene = parentElement.querySelector('.farm')
  scene.view ??= mount(scene)
  scene.view.send = (action) => setTriggerValue('action', action)
  scene.view.update(data)
}
