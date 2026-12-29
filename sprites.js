// 農場的像素圖，全部用程式畫，沒有使用外部素材。座標單位是「一個大像素」。
// 農夫與鐮刀的造型在 art/*.pixelspec.json，一個字元就是一個像素；app.py 會放進 ART。

const BASE = 20 // 剛種下時的高度，每一株都一樣
const TALLEST = 4 // 最高長到四倍，再漲都一樣高；手機上剛好看得到整株
const heightOf = (change) => Math.round(BASE * Math.max(0.12, Math.min(TALLEST, 1 + change)))

function sheet(width, height) {
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, width)
  canvas.height = Math.max(1, height)
  return canvas.getContext('2d')
}

function box(g, x, y, w, h, color) {
  g.fillStyle = color
  g.fillRect(Math.round(x), Math.round(y), w, h)
}

function disc(g, x, y, r, color) {
  for (let row = -r; row <= r; row++) {
    const half = Math.round(Math.sqrt(r * r - row * row))
    box(g, x - half, y + row, half * 2 + 1, 1, color)
  }
}

// 同一個種子永遠得到同一串亂數，韭菜與草地每次都長一樣
function dice(seed) {
  let n = 2166136261
  for (const letter of String(seed)) n = Math.imul(n ^ letter.charCodeAt(0), 16777619)
  return () => {
    n = (n + 0x6d2b79f5) | 0
    let t = Math.imul(n ^ (n >>> 15), 1 | n)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// ---------- 文字 ----------

const BIG = {}
const SMALL = {}
for (const [letters, bitmaps, target] of [
  ['ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.+%',
    '0E11111F111111 1E11111E11111E 0E11101010110E 1E11111111111E 1F10101E10101F 1F10101E101010 0E11101711110E 1111111F111111 ' +
    '0E04040404040E 0702020202120C 11121418141211 1010101010101F 111B1515111111 11191513111111 0E11111111110E 1E11111E101010 ' +
    '0E11111115120D 1E11111E141211 0F10100E01011E 1F040404040404 1111111111110E 11111111110A04 1111111515150A 11110A040A1111 ' +
    '11110A04040404 1F01020408101F 0E11131519110E 040C040404040E 0E11010204081F 1F02040201110E 02060A121F0202 1F101E0101110E ' +
    '0608101E11110E 1F010204080808 0E11110E11110E 0E11110F01020C 0000001F000000 00000000000C0C 0004041F040400 18190204081303', BIG],
  ['0123456789/+-.%',
    '0705050507 0206020207 0701070407 0701070107 0505070101 0704070107 0704070507 0701010202 0705070507 0705070107 0101020404 ' +
    '0002070200 0000070000 0000000002 0501020405', SMALL],
]) {
  bitmaps.split(' ').forEach((rows, i) => { target[letters[i]] = rows.match(/../g).map((row) => parseInt(row, 16)) })
}

function write(g, text, x, y, color, font = BIG) {
  const wide = font === BIG ? 5 : 3
  for (const letter of text) {
    font[letter]?.forEach((row, dy) => {
      for (let bit = 0; bit < wide; bit++) if (row >> (wide - 1 - bit) & 1) box(g, x + bit, y + dy, 1, 1, color)
    })
    x += wide + 1
  }
}

// ---------- 韭菜與鐮刀 ----------

const LEAVES = [['#5DB04F', '#3C8A3C'], ['#7CCB63', '#4FA348'], ['#A6E283', '#6DBD58'], ['#4C9E45', '#2F7836']]
const leeks = new Map()

const DRY = [['#C9C25A', '#94913F'], ['#CDA550', '#94702F']] // 先枯黃，再枯褐

// 健康程度，-10 到 10：跌四成就枯透，漲一倍就最茂盛，中間一點一點變化
const healthOf = (change) => Math.round(change < 0 ? Math.max(-10, change * 25) : Math.min(10, change * 10)) || 0

// 一叢細長扁平的葉子，從白色的根部散開。sway 是 -1、0、1，表示被風吹的方向
// health 小於 0：葉尖枯黃、往下垂；大於 0：葉子越來越密，5 以上開花
function leek(seed, height, sway = 0, health = 0, night = 0) {
  const name = `${seed}/${height}/${sway}/${health}/${night}`
  if (leeks.has(name)) return leeks.get(name)
  if (leeks.size > 3000) leeks.clear()
  const g = sheet(40, height)
  const random = dice(seed)
  const spread = Math.min(1, 0.45 + height / 60), wilt = Math.max(0, -health) / 10
  for (let n = 0; n < 11 + Math.max(0, health); n++) {
    const side = n % 2 ? 1 : -1, tall = n === 9 || n === 10 // 這兩片最高，決定整株的高度
    const root = 20 + side * random() * (n > 10 ? 4 : 2.6)
    const bend = side * (1 + random() * 10) * spread
    const length = Math.round(height * (tall ? 1 : 0.62 + random() * 0.36))
    const [light, dark] = LEAVES[Math.floor(random() * LEAVES.length)]
    const droop = tall ? 0 : wilt * 0.5, steps = length * (droop ? 2 : 1)
    const dry = 1 - wilt * (tall ? 0.6 : 0.75) // 從葉子的哪裡開始枯
    for (let i = 0; i < steps; i++) {
      const t = i / steps
      const x = Math.round(root + (tall ? bend * 0.35 : bend + side * wilt * 3) * t ** 2 + sway * t * t * (height > 24 ? 2 : 1))
      const up = Math.floor(length * (t - droop * t ** 3))
      const white = up < Math.min(4, height / 4) && t < 0.5
      const [front, back] = t > dry ? DRY[t > dry + 0.3 ? 1 : 0] : [light, dark]
      if (t < 0.72) box(g, x + 1, height - 1 - up, 1, 1, white ? '#CFDDAE' : back)
      box(g, x, height - 1 - up, 1, 1, white ? '#FBF9E4' : front)
    }
  }
  for (const [at, tall] of health >= 5 ? health >= 8 ? [[17, 0.86], [24, 0.98]] : [[21, 0.96]] : []) { // 韭菜花
    const top = height - Math.round(height * tall), lean = at + sway
    box(g, lean, top + 3, 1, Math.round(height * tall * 0.5), '#8FD173')
    for (const [dx, dy, wide] of [[-1, 0, 3], [-2, 1, 5], [-2, 2, 5], [-1, 3, 3]]) box(g, lean + dx, top + dy, wide, 1, '#FFFFFF')
    for (const [dx, dy] of [[-1, 1], [1, 2], [0, 0]]) box(g, lean + dx, top + dy, 1, 1, '#F3E3A0')
  }
  if (night) moonlight(g, height, night / 3)
  leeks.set(name, g.canvas)
  return g.canvas
}

// 夜裡的韭菜：越靠近地面越暗，葉子的左上緣有月光；strength 是 0 到 1
function moonlight(g, height, strength) {
  const { canvas } = g, rim = sheet(canvas.width, canvas.height)
  rim.drawImage(canvas, 0, 0)
  rim.globalCompositeOperation = 'destination-out' // 扣掉往右下移一格的自己，只剩左上緣
  rim.drawImage(canvas, 1, 1)
  rim.globalCompositeOperation = 'source-in'
  box(rim, 0, 0, canvas.width, canvas.height, '#C4DAFF')
  g.globalCompositeOperation = 'source-atop'
  for (let band = 0; band < 5; band++) { // 一段一段變暗，才像像素畫
    const top = Math.round(height * band / 5)
    g.globalAlpha = strength * (0.02 + band * 0.07)
    box(g, 0, top, canvas.width, Math.round(height * (band + 1) / 5) - top, '#16204A')
  }
  g.globalAlpha = strength * 0.32
  const lit = Math.round(height * 0.7) // 月光照不到最底下
  g.drawImage(rim.canvas, 0, 0, canvas.width, lit, 0, 0, canvas.width, lit)
  g.globalAlpha = 1
  g.globalCompositeOperation = 'source-over'
}

// 畫一株韭菜。dark 是 0 到 1：夜色存成四級圖，兩級之間疊著淡入，看不出分級
function drawLeek(g, seed, height, sway, health, dark, ...place) {
  const level = Math.floor(dark * 3), more = dark * 3 - level, before = g.globalAlpha
  g.drawImage(leek(seed, height, sway, health, level), ...place)
  if (more < 0.02) return
  g.globalAlpha = before * more
  g.drawImage(leek(seed, height, sway, health, level + 1), ...place)
  g.globalAlpha = before
}

// 韭菜落在土上的影子，往右下斜；越高越長
function drawLeekShadow(g, x, y, height, dark, from) {
  const long = Math.min(16, Math.round(4 + height / 6)), lean = from ? from[1] - from[0] : 0 // 正的是燈在右邊
  const cast = (side, alpha) => { // side 是 1 往右、-1 往左
    if (alpha < 0.02) return
    g.globalAlpha = alpha
    for (let row = 0; row < 3; row++) {
      const wide = Math.max(4, 7 + long - row * 3), start = 4 - row * 2
      box(g, side > 0 ? x - start : x + start - wide + 1, y - 1 + row, wide, 1, '#1A1220')
    }
  }
  const toward = Math.max(0, Math.min(1, lean * 1.5))
  cast(1, (0.16 + dark * 0.15) * (1 - toward) + Math.max(0, Math.min(1, -lean)) * 0.2)
  cast(-1, 0.4 * toward)
  g.globalAlpha = 1
}

// ---------- 農夫與鐮刀 ----------

// 把 PixelSpec 文字畫成圖：依序疊上各圖層，再描一圈外框；另存一份左右相反的
function compile(spec) {
  const [width, height] = spec.canvas, images = {}, ring = spec.outline?.mode === 'solid'
  for (const frame of spec.frames) {
    const pixels = Array.from({ length: height }, () => Array(width).fill(null))
    for (const layer of [...spec.layers].sort((a, b) => (a.z ?? 0) - (b.z ?? 0))) {
      const { rows, dx = 0, dy = 0, mirror, hidden } = { ...layer, ...frame.layers?.[layer.name] }
      if (hidden) continue
      ;(spec.poses?.[rows] ?? rows).forEach((row, y) => [...(mirror ? [...row].reverse() : row)].forEach((letter, x) => {
        if (letter !== '.') pixels[layer.origin[1] + dy + y][layer.origin[0] + dx + x] = spec.palette[letter]
      }))
    }
    const plain = sheet(width, height), flipped = sheet(width, height)
    pixels.forEach((row, y) => row.forEach((color, x) => {
      const edge = ring && !color && [[0, 1], [0, -1], [1, 0], [-1, 0]].some(([dx, dy]) => pixels[y + dy]?.[x + dx])
      if (!color && !edge) return
      box(plain, x, y, 1, 1, color ?? spec.palette[spec.outline.color])
      box(flipped, width - 1 - x, y, 1, 1, color ?? spec.palette[spec.outline.color])
    }))
    images[frame.name] = plain.canvas
    images[`${frame.name}<`] = flipped.canvas
  }
  return images
}
const farmer = compile(ART.farmer)
const sickle = compile(ART.sickle)
const chop = compile(ART.chop)
const slash = compile(ART.slash)
const combo = compile(ART.combo)
const comboLight = compile(ART.combo_fx)
const pull = compile(ART.pull)
const dirt = compile(ART.pull_fx)
const trees = compile(ART.trees)
const props = compile(ART.props)
const ground = compile(ART.ground)
const bits = compile(ART.bits)
const lamp = compile(ART.lamp), lantern = compile(ART.lantern)
const glow = compile(ART.harvest_fx)

// 動作播到第 t 秒是哪一格；播完回傳 null
function frameAt({ clips }, name, t) {
  const { frames, duration_ms: times } = clips[name]
  if (t < 0) return null
  for (let n = 0; n < frames.length; n++) {
    t -= times[n] / 1000
    if (t < 0) return frames[n]
  }
  return null
}

// 砍擊的人物、鐮刀與刀光；(x, y) 是腳底中央，刀光在劈下的前一刻開始
function drawChop(g, x, y, t, from) {
  const at = ([middle, feet]) => [Math.round(x) - middle, Math.round(y) - feet]
  const body = frameAt(ART.chop, 'chop', t), light = frameAt(ART.slash, 'slash', t - 0.2)
  if (body) drawBody(g, chop[body], ...at(ART.chop.anchor_px), from)
  if (light) g.drawImage(slash[light], ...at(ART.slash.anchor_px))
}

// 拔根；(x, y) 是腳底中央。前兩拉只鬆動一點，第三下才整個拔出來
const PULL = ART.pull.clips.pull.duration_ms.reduce((sum, ms) => sum + ms, 0) / 1000, OUT = PULL - 0.6
function drawPull(g, x, y, t, from) {
  const at = ([middle, feet], dx = 0) => [Math.round(x) - middle + dx, Math.round(y) - feet]
  const body = frameAt(ART.pull, 'pull', t), dust = frameAt(ART.pull_fx, 'pull', t - OUT + 0.05)
  if (body) drawBody(g, pull[body], ...at(ART.pull.anchor_px), from)
  if (dust) g.drawImage(dirt[dust], ...at(ART.pull_fx.anchor_px, 14))
}

// 收成有四種場面，看這株賺多少：0 賠錢、1 小賺、2 賺五成（開花了）、3 翻倍、4 長到最高
const tierOf = (gain) => gain < 0 ? 0 : gain < 0.5 ? 1 : gain < 1 ? 2 : gain < TALLEST - 1 ? 3 : 4
const PAUSE = [0, 0, 0.05, 0.1, 0.14] // 割斷的瞬間停一下，越豐收停越久
const LONGER = [0, 0, 0.1, 0.4, 1.1] // 多慶祝幾秒
const BITS = [['leaf', 12], null, ['petal', 14], ['coin', 14], ['coin', 26]]

// 割斷後第 t 秒的特效；(x, y) 是韭菜根部，tall 是割下的高度，(px, py) 是農夫腳底
function drawHarvest(g, tier, t, x, y, tall, px, py, seed) {
  const burst = (clip, start, bx, by) => {
    const frame = frameAt(ART.harvest_fx, clip, t - start), [middle, bottom] = ART.harvest_fx.anchor_px
    if (frame) g.drawImage(glow[frame], Math.round(bx) - middle, Math.round(by) - bottom)
  }
  if (tier === 2) burst('bloom', 0, x, y - tall / 2)
  if (tier >= 3) burst('gold', 0, x, y - tall / 2)
  if (tier === 4) [[0.6, -30, -34], [0.95, 26, -44], [1.3, -8, -56], [1.65, 34, -30]].forEach(([start, dx, dy]) => burst('firework', start, px + dx, py + dy + 16))
  if (!BITS[tier]) return
  const [kind, count] = BITS[tier], random = dice(seed), fall = kind === 'coin' ? 190 : 26
  for (let n = 0; n < count; n++) {
    const wave = kind === 'coin' ? 0.35 + (n % 13) * 0.05 + (n > 12 ? 0.8 : 0) : random() * 0.25, side = random() * 2 - 1, up = random(), age = t - wave
    if (age < 0) continue
    const coin = kind === 'coin', from = coin ? [px, py - 24] : [x + side * 6, y - 4 - up * Math.max(6, tall - 6)]
    const speed = coin ? -70 - up * 45 : kind === 'petal' ? -26 - up * 16 : -4, floor = py + 1 + (n % 5)
    let height = from[1] + speed * age + fall * age * age / 2
    let across = from[0] + side * (coin ? 34 : 16) * age + (coin ? 0 : Math.sin(age * 5 + n) * 3)
    const land = coin ? (-speed + Math.sqrt(speed * speed + 2 * fall * (floor - from[1]))) / fall : (floor - from[1]) / 26 + 0.5
    if (age > land) { // 落地後躺一下再消失；金幣先小跳一下
      const rest = age - land
      if (rest > 0.5) continue
      height = floor - (coin && rest < 0.2 ? Math.sin(rest / 0.2 * Math.PI) * 4 : 0)
      across = from[0] + side * (coin ? 34 : 16) * land
    } else height = Math.min(height, floor)
    const { frames, duration_ms: times } = ART.bits.clips[kind]
    g.drawImage(bits[frames[Math.floor(age * 1000 / times[0] + n) % frames.length]], Math.round(across) - 4, Math.round(height) - 7)
  }
}

// 場景物件；(x, y) 是底部中央
function drawBody(g, image, x, y, from) {
  g.drawImage(image, x, y)
  drawRelief(g, image, x, y, from)
}

function drawProp(g, set, name, x, y, from) {
  const [middle, bottom] = (set === trees ? ART.trees : set === props ? ART.props : ART.ground).anchor_px
  drawBody(g, set[name], Math.round(x) - middle, Math.round(y) - bottom, from)
}

// 地上的影子，左上方來的光
function drawShadow(g, x, y, half) {
  g.globalAlpha = 0.2
  for (let row = -3; row <= 3; row++) {
    const wide = Math.round(half * Math.sqrt(1 - (row / 3.6) ** 2))
    box(g, x - wide + 3, y + row, wide * 2, 1, '#24361A')
  }
  g.globalAlpha = 1
}

function drawRack(g, x, y, full, from) { // full 表示鐮刀掛在上面
  drawProp(g, props, 'rack', x, y, from)
  if (full) g.drawImage(sickle.carry, x - 5, y - 16)
}

// 收成箱：割下的韭菜紮成一把一把插在裡面，count 是有幾筆，放滿是五把；後排先畫，才會被前排擋住
const BUNCHES = [[4, -5, 17, '<'], [5, 5, 17, ''], [1, -9, 14, ''], [3, 0, 14, '<'], [2, 9, 14, '<']] // [第幾筆才出現, 左右, 高低, 鏡像]
function drawBin(g, x, y, count, from) {
  drawProp(g, props, 'crate', x, y, from)
  for (const [order, dx, up, flip] of BUNCHES) if (count >= order) drawProp(g, props, `bundle${flip}`, x + dx, y - up, from)
}

// 八個方向：畫了下、右下、右、右上、上，朝左的三個用鏡像
const FACES = ['right', 'down-right', 'down', 'down-left', 'left', 'up-left', 'up', 'up-right']
const faceOf = (dx, dy) => FACES[(Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) + 8) % 8]

// (x, y) 是腳底中央；step 是走路的第幾格，0 表示站著。pose 是收成時的姿勢，armed 表示手上拿著鐮刀
function drawFarmer(g, x, y, face, step, time, pose, armed, from) {
  const flip = face.includes('left') && !pose, side = face.replace('left', 'right')
  let name = pose
  if (!name && step) name = side + ['-a', '', '-b', ''][step % 4]
  if (!name) name = face === 'down' && time % 3.4 < 0.13 ? 'down-blink' : time % 1.6 < 0.7 ? `${side}-breathe` : side // 站著會呼吸和眨眼
  const [middle, feet] = ART.farmer.anchor_px
  g.globalAlpha = 0.25
  box(g, x - 8, y - 1, 16, 2, '#24150A')
  g.globalAlpha = 1
  if (armed && !pose) name = `armed-${name}` // 手握刀柄、刀垂在身側的那一份
  drawBody(g, farmer[flip ? `${name}<` : name], Math.round(x) - middle, Math.round(y) - feet, from)
}

// 三連擊：每一下的 [姿勢, 秒數]、刀光何時開始、往前踏幾格
const HITS = [
  { poses: [['up', 0.07], ['low', 0.23]], light: 0.04, step: 6 },
  { poses: [['low', 0.05], ['up', 0.25]], light: 0.02, step: 6 },
  { poses: [['up', 0.12], ['out', 0.36]], light: 0.08, step: 11 },
]
// 出刀時往前踏的距離：起手不動，揮出去那一刻衝得快、收得慢
const stepAt = (n, t) => HITS[n].step * (1 - (1 - Math.max(0, Math.min(1, (t - HITS[n].poses[0][1]) / 0.12))) ** 3)
const hitTime = (n) => HITS[n].poses.reduce((sum, [, seconds]) => sum + seconds, 0)

function drawCombo(g, x, y, face, n, t, from) {
  const { poses, light } = HITS[n], turn = FACES.indexOf(face), flip = face.includes('left')
  const early = t < poses[0][1], cx = Math.round(x), cy = Math.round(y)
  const name = `${face.replace('left', 'right')}-${poses[early ? 0 : 1][0]}`, [middle, feet] = ART.combo.anchor_px
  g.globalAlpha = 0.25
  box(g, cx - 8, cy - 1, 16, 2, '#24150A')
  g.globalAlpha = 1
  const clip = `${turn % 2 ? 'diagonal' : 'straight'}-${n + 1}`, frame = frameAt(ART.combo_fx, clip, t - light)
  const shine = () => { // 刀光只畫正向與斜向，其餘方向轉 90 度，像素不會糊
    if (!frame) return
    g.save()
    g.translate(cx, cy - 12)
    g.rotate(Math.floor(turn / 2) * Math.PI / 2)
    g.drawImage(comboLight[frame], -32, -32)
    g.restore()
  }
  if (face.includes('up')) shine()
  drawBody(g, combo[flip ? `${name}<` : name], cx - middle, cy - feet, from)
  if (!face.includes('up')) shine()
}

// ---------- 天色 ----------

// 一圈燈光：由內到外分六級，級與級之間用網點過渡，保持像素感。地面是斜著看的，所以上下扁一點
const pools = new Map()
const DOTS = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
function lightPool(radius, color) {
  const name = `${radius}/${color}`
  if (pools.has(name)) return pools.get(name)
  const high = Math.round(radius * 0.7), g = sheet(radius * 2, high * 2)
  for (let y = 0; y < high * 2; y++) for (let x = 0; x < radius * 2; x++) {
    const near = 1 - Math.hypot((x + 0.5 - radius) / radius, (y + 0.5 - high) / high)
    if (near <= 0) continue
    const level = Math.floor(near * near * (3 - 2 * near) * 12 + DOTS[y % 4 * 4 + x % 4] / 16) // 中間亮、外圈慢慢淡掉，看不出邊
    if (level < 1) continue
    g.globalAlpha = Math.min(12, level) / 12
    box(g, x, y, 1, 1, color)
  }
  pools.set(name, g.canvas)
  return g.canvas
}

// 每個像素朝哪一面：從輪廓往內鼓起來，再加上圖案自己的明暗，做法參考 agent-sprite-forge 的 light_normals。
// 回傳朝左、右、上、下各一張：越正對那個方向越實，燈在哪一側就疊哪幾張
const reliefs = new WeakMap(), ROUND = 5
function reliefOf(image) {
  if (reliefs.has(image)) return reliefs.get(image)
  const { width: w, height: h } = image, { data } = image.getContext('2d').getImageData(0, 0, w, h)
  const solid = (x, y) => x >= 0 && y >= 0 && x < w && y < h && data[(y * w + x) * 4 + 3] > 0
  const depth = new Float32Array(w * h), high = new Float32Array(w * h)
  const at = (list, x, y) => x < 0 || y < 0 || x >= w || y >= h ? 0 : list[y * w + x]
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (solid(x, y)) depth[y * w + x] = Math.min(at(depth, x - 1, y), at(depth, x, y - 1)) + 1
  for (let y = h - 1; y >= 0; y--) for (let x = w - 1; x >= 0; x--) if (solid(x, y)) depth[y * w + x] = Math.min(depth[y * w + x], at(depth, x + 1, y) + 1, at(depth, x, y + 1) + 1)
  for (let n = 0; n < w * h; n++) {
    if (!depth[n]) continue
    const inside = Math.min(1, depth[n] / ROUND), tone = (data[n * 4] * 0.21 + data[n * 4 + 1] * 0.72 + data[n * 4 + 2] * 0.07) / 255
    high[n] = Math.sqrt(1 - (1 - inside) ** 2) * ROUND * 0.8 + tone * 2
  }
  const sides = [0, 1, 2, 3].map(() => new ImageData(w, h))
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!depth[y * w + x]) continue
    const across = (at(high, x + 1, y) - at(high, x - 1, y)) / 2, down = (at(high, x, y + 1) - at(high, x, y - 1)) / 2, long = Math.hypot(across, down, 1)
    ;[across, -across, down, -down].forEach((slope, side) => { // 分三階，才像像素畫
      const facing = slope / long
      sides[side].data[(y * w + x) * 4 + 3] = facing > 0.72 ? 255 : facing > 0.45 ? 165 : facing > 0.2 ? 75 : 0
    })
  }
  const made = sides.map((pixels) => {
    const mask = sheet(w, h), tinted = (color) => { const g = sheet(w, h); g.drawImage(mask.canvas, 0, 0); g.globalCompositeOperation = 'source-in'; box(g, 0, 0, w, h, color); return g.canvas }
    mask.putImageData(pixels, 0, 0)
    return { bright: tinted('#FFE0A0'), shade: tinted('#141034') }
  })
  reliefs.set(image, made)
  return made
}

// 把燈光打在剛畫好的圖上。from 是四個方向各有多少光：[左, 右, 上, 下]
function drawRelief(g, image, x, y, from) {
  if (!from) return
  const sides = reliefOf(image), before = g.globalAlpha
  from.forEach((power, side) => {
    if (power < 0.03) return
    g.globalCompositeOperation = 'overlay' // 變亮但留著原本的顏色
    g.globalAlpha = before * Math.min(1, power) * 0.9
    g.drawImage(sides[side].bright, x, y)
    g.globalCompositeOperation = 'source-over'
    g.globalAlpha = before * Math.min(1, power) * 0.38
    g.drawImage(sides[side ^ 1].shade, x, y) // 背光面
  })
  g.globalAlpha = before
}

// lights 照到 (x, y) 的光，拆成四個方向
function shineOn(lights, x, y) {
  const from = [0, 0, 0, 0]
  for (const light of lights) {
    const dx = light.x - x, dy = light.lamp - y, far = Math.hypot(dx, dy), near = 1 - far / light.radius
    if (near <= 0 || !light.power) continue
    const power = light.power * Math.min(1, near * 1.6)
    from[dx < 0 ? 0 : 1] += power * Math.abs(dx) / (far + 4)
    from[dy < 0 ? 2 : 3] += power * Math.abs(dy) / (far + 4)
  }
  return from.some((power) => power >= 0.03) ? from : null
}

// 傍晚一盞一盞點亮，早上再一盞一盞關掉；白天完全不亮。order 是第幾盞
function lampGlow(hour, order) {
  const late = order * 7 % 5 * 0.06, ease = (t) => { const x = Math.max(0, Math.min(1, t)); return x * x * (3 - 2 * x) }
  return hour > 12 ? ease((hour - 17.9 - late) / 0.7) : 1 - ease((hour - 5.3 - late) / 0.7)
}

const SKY = [[0, [122, 136, 204], 1], [4, [122, 136, 204], 1], [5.2, [168, 158, 214], 0.75], [6.2, [246, 200, 196], 0.35], [7.5, [255, 232, 206], 0.05], [9, [255, 246, 230], 0], [12, [255, 255, 255], 0],
  [14, [255, 255, 255], 0], [16, [255, 240, 208], 0], [17.3, [255, 216, 164], 0.1], [18.3, [246, 184, 160], 0.4], [19.3, [178, 152, 204], 0.75], [20.5, [122, 136, 204], 1], [24, [122, 136, 204], 1]]

function skyAt(hour) {
  const next = Math.max(1, SKY.findIndex(([at]) => at > hour))
  const [from, colorA, darkA] = SKY[next - 1], [to, colorB, darkB] = SKY[next]
  const straight = (hour - from) / (to - from), t = straight * straight * (3 - 2 * straight) // 兩頭慢、中間快，接起來才沒有稜角
  const color = colorA.map((value, n) => Math.round(value + (colorB[n] - value) * t))
  // 韭菜與人物只染 soft（四分之三），晚上也看得清楚；地面先染 base，再一起染 soft，合起來剛好是 color
  const soft = color.map((value) => Math.round(255 - (255 - value) * 0.75))
  const base = color.map((value, n) => Math.round(value / soft[n] * 255))
  return { base: `rgb(${base})`, soft: `rgb(${soft})`, dark: darkA + (darkB - darkA) * t }
}
