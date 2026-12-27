"""Live-Kurse direkt im Browser über öffentliche Datenströme (ohne Key)."""
import json
from pathlib import Path

import boerse
import coinlist

HTML = """
<style>
 body{margin:0;font-family:-apple-system,"Segoe UI",sans-serif;color:#e7ebf2;background:transparent}
 .l,.s{font-size:12px;color:#8b96a8} #p{font-size:30px;font-weight:600;font-variant-numeric:tabular-nums}
 #c{font-size:14px}
</style>
<div class="l">BTC live (USD, Coinbase)</div><div id="p">…</div><div id="c"></div><div class="s" id="s">Verbinde …</div>
<script>
const $ = id => document.getElementById(id);
const num = (x, n) => x.toLocaleString("de-DE", {minimumFractionDigits: n, maximumFractionDigits: n});
let last = 0, shown = 0, ws;
function offline(text) { $("p").style.opacity = .4; $("s").textContent = text; }
function connect() {
  ws = new WebSocket("wss://ws-feed.exchange.coinbase.com");
  ws.onopen = () => { last = Date.now(); ws.send(JSON.stringify(
    {type: "subscribe", product_ids: ["BTC-USD"], channels: ["ticker", "heartbeat"]})); };
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    last = Date.now();
    if (m.type !== "ticker") return;
    if (document.hidden || Date.now() - shown < 250) return; shown = Date.now();
    const price = Number(m.price), change = (price / Number(m.open_24h) - 1) * 100;
    $("p").textContent = num(price, 2); $("p").style.opacity = 1;
    $("c").textContent = (change >= 0 ? "+" : "") + num(change, 2) + " % in 24 h";
    $("c").style.color = change >= 0 ? "#3fb68b" : "#e2646a";
    $("s").textContent = "Letzter Handel " + new Date(m.time).toLocaleTimeString("de-DE");
  };
  ws.onclose = () => { offline("Getrennt, verbinde neu …"); setTimeout(connect, 3000); };
}
// Nach 10 s ohne Nachricht gilt der Kurs als veraltet und die Verbindung wird neu aufgebaut.
setInterval(() => { if (last && Date.now() - last > 10000) { offline("Keine Daten, Kurs veraltet"); ws.close(); } }, 2000);
connect();
</script>
"""


# Logos liegen fertig in logos.json (Herkunft: QUELLEN.md). Fehlt eines, erscheint der erste Buchstabe.
_file = next((p for p in (Path(__file__).parent / "brand" / "logos.json", Path(__file__).parent / "logos.json") if p.exists()), None)
LOGOS = _file.read_text(encoding="utf-8") if _file else "{}"
# Die Logos der übrigen Coins lädt der Browser bei Bedarf von CoinGecko.
LOGOS = json.dumps({**{c["k"]: c["image"] for c in coinlist.COINS}, **(_l := json.loads(LOGOS)), **({"3SIL": _l["SILBER"]} if "SILBER" in _l else {})}, ensure_ascii=False)
# Kürzel, Name, Quelle, Kürzel an der Börse, Farbe. Gleiche Quellen wie im Chart (chart.html), nur Bitcoin wie auf der Startseite von Coinbase.
WATCH = {"Krypto": [("BTC", "Bitcoin", "coinbase", "BTC-USD", "#e8963a"), ("ETH", "Ethereum", "spot", "ETHUSDT", "#6f7fd9"), ("SOL", "Solana", "spot", "SOLUSDT", "#9b6bf2"),
                    ("HYPE", "Hyperliquid", "hyper", "@107", "#3fb9a5"), ("AAVE", "Aave", "spot", "AAVEUSDT", "#8f86e8"), ("PUMP", "Pump.fun", "spot", "PUMPUSDT", "#4fae7b"),
                    ("KAS", "Kaspa", "future", "KASUSDT", "#5fb8ad"), ("SUI", "Sui", "spot", "SUIUSDT", "#5aa9e6"), ("RAY", "Raydium", "spot", "RAYUSDT", "#4d8df0"), ("FET", "Fetch.ai", "spot", "FETUSDT", "#7a8bb0"),
                    ("WIF", "dogwifhat", "spot", "WIFUSDT", "#b98a62"), ("PENDLE", "Pendle", "spot", "PENDLEUSDT", "#5a9fc4")],
         "Aktien": [("NASDAQ", "Nasdaq 100, in Punkten", "hyper", "xyz:XYZ100", "#4fa3c7"), ("S&P 500", "In Punkten", "hyper", "xyz:SP500", "#d0605e"), ("MSTR", "Strategy", "hyper", "xyz:MSTR", "#e07b39"),
                    ("ASST", "Strive", "bitget", "RASSTUSDT", "#c9a24b"), ("CRCL", "Circle", "hyper", "xyz:CRCL", "#5b8def")],
         "Rohstoffe": [("GOLD", "Je Feinunze", "future", "XAUUSDT", "#d9b13b"), ("SILBER", "Je Feinunze", "future", "XAGUSDT", "#9aa7b8"), ("3SIL", "Silber 3x, in Euro", "boerse", "XS3306516876", "#8fa3c7"), ("ÖL", "WTI, je Barrel", "hyper", "xyz:CL", "#a0705a")]}


def markets():
    """Werte der Kursleiste. Das gehebelte Silber erscheint erst, wenn der Key für die Börsenkurse eingetragen ist."""
    return WATCH if boerse.key() else {g: [x for x in items if x[2] != "boerse"] for g, items in WATCH.items()}


def catalog():
    """Alles, was es in Halvora gibt: dieselben Gruppen, bei Krypto die 100 größten Coins, größter Marktwert zuerst."""
    m = markets()
    coins = {**{c["k"]: (c["k"], c["name"], c["src"], c["sym"], c["color"]) for c in coinlist.COINS}, **{x[0]: x for x in m["Krypto"]}}
    return {**m, "Krypto": [coins[k] for k in coinlist.ranked()]}


# Kursleiste am rechten Rand. Ab 1400 Pixeln steht sie fest neben dem Inhalt, darunter fährt sie auf Knopfdruck herein.
# Der Zustand steht als data-kurse="auf" oder "zu" an der Seite, gesetzt vom Skript in WATCHLIST.
PANEL_CSS = """<style>
[data-testid="stLayoutWrapper"]:has(>.st-key-quotes){position:absolute!important}
.st-key-quotes{position:fixed!important;top:0;right:0;bottom:0;width:40px!important;z-index:999980;background:#111822;border-left:1px solid #273142;gap:0!important;overflow:hidden}
.st-key-quotes *:has(iframe){position:static!important}
div.st-key-quotes.st-key-quotes iframe{position:absolute;inset:0;height:100%!important;min-height:0!important;width:100%!important;display:block}
.st-key-quotes>*:not(:has(iframe)){display:none!important}
[data-testid="stMain"]{margin-right:40px;width:auto!important}
[data-testid="stHeader"]{right:40px!important;width:auto!important}
[data-kurse="auf"] .st-key-quotes{width:288px!important;z-index:1000000;box-shadow:0 0 0 100vmax #0008}
@media(min-width:1400px){
 html:not([data-kurse="zu"]) .st-key-quotes{width:276px!important;z-index:999980;box-shadow:none}
 html:not([data-kurse="zu"]) [data-testid="stMain"]{margin-right:276px}
 html:not([data-kurse="zu"]) [data-testid="stHeader"]{right:276px!important}
 html:not([data-kurse="zu"]) [data-testid="stMainBlockContainer"]{padding-left:2.6rem;padding-right:2.6rem}}
@media(max-width:767px){
 [data-testid="stMain"]{margin-right:0}
 [data-testid="stHeader"]{right:0!important}
 html:not([data-kurse="auf"]) .st-key-quotes{top:auto;right:14px;bottom:calc(64px + env(safe-area-inset-bottom));width:104px!important;height:44px!important;border:0;border-radius:22px;background:#6ea8fe;box-shadow:0 4px 18px #000a}
 [data-kurse="auf"] .st-key-quotes{width:min(320px,86vw)!important}}
</style>"""
WATCHLIST = """
<style>
 body{margin:0;font-family:-apple-system,"Segoe UI",sans-serif;color:#e7ebf2;background:transparent;font-size:14px}
 html,body{height:100%} body{display:flex;flex-direction:column} [hidden]{display:none!important} button:focus-visible{outline:2px solid #6ea8fe!important;outline-offset:-2px;border-radius:6px}
 .t{all:unset;box-sizing:border-box;display:flex;width:100%;align-items:center;justify-content:space-between;cursor:pointer;height:38px;font-size:13px;font-weight:600;color:#8b96a8}
 .t::after{content:"";width:7px;height:7px;margin-right:4px;border:solid #8b96a8;border-width:0 2px 2px 0;transform:rotate(-135deg);transition:transform .15s}
 .t[aria-expanded=false]::after{transform:rotate(45deg)} .t:hover{color:#6ea8fe}
 #top{flex:none;display:flex;align-items:center;justify-content:space-between;height:60px;padding:0 10px 0 16px;border-bottom:1px solid #273142;font-size:17px;font-weight:600}
 #shut{all:unset;cursor:pointer;width:36px;height:36px;border-radius:8px;display:grid;place-items:center} #shut:hover{background:#1d2633}
 #shut::after{content:"";width:9px;height:9px;border:solid #a9b4c4;border-width:2px 2px 0 0;transform:rotate(45deg);margin-left:-4px}
 #l{flex:1;min-height:0;overflow-y:auto;padding:4px 14px 56px 16px;scrollbar-width:thin;scrollbar-color:#33405a transparent}
 #open{all:unset;box-sizing:border-box;cursor:pointer;height:100%;width:100%;display:flex;flex-direction:column;align-items:center;gap:14px;padding-top:24px;font-weight:600;color:#a9b4c4}
 #open:hover{color:#6ea8fe;background:#161d27} #open::before{content:"";width:9px;height:9px;border:solid currentColor;border-width:0 0 2px 2px;transform:rotate(45deg);margin-left:4px} #open span{writing-mode:vertical-rl;font-size:14px;letter-spacing:.02em}
 body.pill #open{flex-direction:row;justify-content:center;padding:0;gap:9px;color:#0e131a;background:none} body.pill #open span{writing-mode:horizontal-tb;font-size:15px}
 body.pill #open::before{width:16px;height:12px;border:0;transform:none;margin:0;background:linear-gradient(currentColor,currentColor) 0 100%/4px 6px,linear-gradient(currentColor,currentColor) 6px 100%/4px 12px,linear-gradient(currentColor,currentColor) 12px 100%/4px 9px;background-repeat:no-repeat}
 .r{all:unset;box-sizing:border-box;width:100%;cursor:pointer;display:flex;align-items:center;gap:9px;height:43px;border-bottom:1px solid #1f2835;transition:opacity .3s}
 .r:hover .n b,.r:focus-visible .n b{color:#6ea8fe} .r:focus-visible{outline:2px solid #6ea8fe;outline-offset:-2px;border-radius:6px}
 .i{flex:none;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;color:#0e131a}
 .g{box-shadow:0 0 0 1px #33405a} .g img{width:28px;height:28px;display:block}
 .n{flex:1;min-width:0} .n b{display:block;font-weight:600;line-height:18px} .n span{display:block;font-size:12px;color:#8b96a8;line-height:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 .p{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap} .p b{display:block;font-weight:600;line-height:18px} .p span{font-size:12px;line-height:16px;display:block}
 #edit{all:unset;cursor:pointer;margin-left:auto;margin-right:4px;padding:6px 10px;border-radius:8px;font-size:13px;font-weight:600;color:#6ea8fe} #edit:hover{background:#1d2633} #edit:focus-visible{outline:2px solid #6ea8fe}
 #e{flex:1;min-height:0;overflow-y:auto;padding:12px 12px 56px;scrollbar-width:thin;scrollbar-color:#33405a transparent} #q{box-sizing:border-box;width:100%;height:38px;padding:0 11px;border:1px solid #33405a;border-radius:10px;background:#0e141d;color:#e7ebf2;font:inherit;font-size:16px} #q:focus{outline:2px solid #6ea8fe;outline-offset:-1px} #q::placeholder{color:#76849a;font-size:14px}
 .h{font-size:13px;font-weight:600;color:#8b96a8;margin:16px 0 4px} .h.x{color:#e7ebf2;font-size:14px} .z{display:flex;align-items:center;gap:9px;height:43px;border-bottom:1px solid #1f2835;background:#111822} .z.up{position:relative;z-index:2;background:#1d2738;border-radius:8px}
 .z button{all:unset;box-sizing:border-box;cursor:pointer;flex:none;width:34px;height:34px;border-radius:9px;display:grid;place-items:center;font-size:20px;line-height:1;color:#8b96a8} .z button:hover{background:#22304a;color:#fff} .z .add{color:#6ea8fe} .z .on{color:#3fb68b;font-size:16px}
 .z .m{width:22px;margin-left:-4px;cursor:grab;touch-action:none;background:radial-gradient(circle,#6d7a8f 1.300px,transparent 1.700px) 50% 50%/6px 6px content-box;padding:11px 5px;height:40px} .w{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap} .w button{all:unset;cursor:pointer;border:1px solid #33405a;border-radius:9px;padding:7px 11px;font-size:13px;color:#c6cedb} .w button:hover{border-color:#6ea8fe}
 .none{padding:18px 0;color:#8b96a8;font-size:13px;line-height:1.5} .old{opacity:.4} #f{font-size:12px;color:#8b96a8;line-height:16px;padding-top:8px}
</style><button id="open"><span>Kurse</span></button><div id="top" hidden><span id="ttl">Aktuelle Kurse</span><button id="edit">Anpassen</button><button id="shut" aria-label="Kurse ausblenden" title="Ausblenden"></button></div><div id="l" hidden></div><div id="e" hidden><input id="q" type="search" placeholder="Coin, Aktie oder Rohstoff suchen" aria-label="Suchen" autocomplete="off"><div id="mine"></div><div id="rest"></div></div>
<script>
const CHART = {"ÖL": "OEL", "S&P 500": "SPX", "NASDAQ": "NDX"}, ALL = /*ALL*/, USUAL = /*USUAL*/, LOGO = /*LOGO*/, UP = "#3fb68b", DOWN = "#e2646a", rows = {}, quiet = new Set();
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const num = (x, n) => x.toLocaleString("de-DE", {minimumFractionDigits: n, maximumFractionDigits: n});
const price = x => num(x, x >= 10000 ? 0 : x >= 1 ? 2 : Math.min(10, 3 - Math.floor(Math.log10(x))));
let shut = {}; try { shut = JSON.parse(localStorage.getItem("halvora-shut")) || {}; } catch (e) {}
function fold(name, parent, cls) {
  const b = el("button", cls, name), box = el("div");
  const show = () => { box.hidden = !!shut[name]; b.setAttribute("aria-expanded", !shut[name]); };
  b.onclick = () => { shut[name] = !shut[name]; try { localStorage.setItem("halvora-shut", JSON.stringify(shut)); } catch (e) {} show(); };
  parent.append(b, box); show(); return box;
}
const all = document.getElementById("l"), foot0 = el("div", "", "Verbinde …"); foot0.id = "f";
const INFO = {}; for (const [group, items] of Object.entries(ALL)) for (const [short, name, src, sym, color] of items) INFO[short] = {short, name, src, sym, color, group};
// Eigene Liste und Favoriten liegen im Browser des Besuchers, in der App-Hülle zusätzlich eine Kopie
const LISTS = "halvora-listen", SHELL = "https://analysetool.github.io", FRESH = {};
const lists = () => { try { const o = JSON.parse(localStorage.getItem(LISTS)); return o && typeof o === "object" ? o : {}; } catch (e) { return {}; } };
const chosen = () => { const l = lists().kurse; return Array.isArray(l) ? l.filter(k => INFO[k]) : USUAL; };
const shell = m => { try { if (top !== parent) top.postMessage(m, SHELL); } catch (e) {} };
const backup = () => { const o = lists(); if (o.changed) shell({halvora: "listen-set", data: JSON.stringify(o)}); };
function choose(kurse) { const o = {...lists(), kurse, changed: Date.now()}; if (!kurse) delete o.kurse; try { localStorage.setItem(LISTS, JSON.stringify(o)); } catch (e) {} backup(); build(); }
// Was im Portfolio liegt, braucht einen Kurs, auch wenn es nicht in der Liste steht
const owned = () => { try { return [...new Set(JSON.parse(localStorage.getItem("halvora-portfolio")).tx.map(x => x.a))].filter(k => INFO[k] && INFO[k].src !== "boerse"); } catch (e) { return []; } };
function logo(c) {
  const i = el("div", "i", c.short[0]); i.style.background = c.color; if (!LOGO[c.short]) return i;
  const g = el("img"); g.alt = ""; g.loading = "lazy"; g.onerror = () => { i.className = "i"; i.textContent = c.short[0]; i.style.background = c.color; }; g.src = LOGO[c.short]; i.className = "i g"; i.style.background = ""; i.replaceChildren(g); return i;
}
function make(c) {
  const r = el("button", "r old"), n = el("div", "n"), p = el("div", "p"), a = el("b", "", "…"), b = el("span", "", "");
  r.title = c.short + " im Chart öffnen"; r.onclick = () => openChart(CHART[c.short] || c.short);
  n.append(el("b", "", c.short), el("span", "", c.name)); p.append(a, b); r.append(logo(c), n, p);
  const row = {r, a, b, src: c.src, sym: c.sym, short: c.short}, [now, before, t] = FRESH[c.short] ? [...FRESH[c.short], Date.now()] : recall()[c.short] || [];
  if (now > 0 && Date.now() - t < 864e5) paint(row, now, before); return row;
}
function build() {
  const list = chosen(), want = new Set([...list, ...owned()]), at = all.scrollTop;
  for (const [id, row] of Object.entries(rows)) if (!want.has(row.short)) delete rows[id];
  for (const k of want) rows[INFO[k].src + INFO[k].sym] ??= make(INFO[k]);
  all.replaceChildren();
  for (const group of Object.keys(ALL)) { const mine = list.filter(k => INFO[k].group === group); if (mine.length) fold(group, all, "t").append(...mine.map(k => rows[INFO[k].src + INFO[k].sym].r)); }
  if (!list.length) all.append(el("div", "none", "Deine Liste ist leer. Tippe oben auf „Anpassen“ und wähle aus, was du sehen willst."));
  all.append(foot0); all.scrollTop = at; sync();
}
// Auf und zu: Auf großen Bildschirmen merkt sich das Gerät die Wahl, sonst startet die Leiste geschlossen
const wide = () => parent.innerWidth >= 1400, root = parent.document.documentElement;
let isOpen = null, was = null, editing = false;
function panel(open, keep) {
  isOpen = open; root.dataset.kurse = open ? "auf" : "zu";
  document.getElementById("open").hidden = open; document.getElementById("top").hidden = !open; all.hidden = !open || editing; document.getElementById("e").hidden = !open || !editing;
  document.body.classList.toggle("pill", !open && parent.innerWidth < 768);
  if (keep && wide()) try { localStorage.setItem("halvora-kurse", open ? "auf" : "zu"); } catch (e) {}
}
function adapt() {
  if (was === wide()) return panel(isOpen);
  was = wide(); let saved = null; try { saved = localStorage.getItem("halvora-kurse"); } catch (e) {}
  panel(was && saved !== "zu");
}
document.getElementById("open").onclick = () => { panel(true, true); document.getElementById("shut").focus({focusVisible: false}); };
document.getElementById("shut").onclick = () => panel(false, true);
const away = e => { if (isOpen && !wide() && (e.type !== "keydown" || e.key === "Escape")) panel(false); };
parent.addEventListener("resize", adapt); parent.document.addEventListener("pointerdown", away); for (const d of [document, parent.document]) d.addEventListener("keydown", away);
addEventListener("pagehide", () => { parent.removeEventListener("resize", adapt); parent.document.removeEventListener("pointerdown", away); parent.document.removeEventListener("keydown", away); });
adapt();
function openChart(coin) {
  try { sessionStorage.setItem("halvora-open", coin); } catch (e) {}
  const page = parent.document, find = q => [...page.querySelectorAll(q)];
  for (let n = 0; n < parent.frames.length; n++) parent.frames[n].postMessage({halvoraCoin: coin}, "*");  // Chart ist schon offen
  const own = find('[data-testid="stMain"] [data-testid="stButtonGroup"] button').find(b => b.textContent.trim() === "Halvora-Chart");
  if (own && own.getAttribute("aria-checked") === "false") own.click();  // gerade ist TradingView gewählt
  find("a").find(a => /\\/chart\\/?$/.test(new URL(a.href, parent.location.href).pathname))?.click();
  if (!wide()) panel(false);  // sonst verdeckt die Leiste den Chart
}
// Kurse an das Portfolio weitergeben, damit es keine eigenen Verbindungen braucht
let bus, due = 0, asked = 0; try { bus = new BroadcastChannel("halvora-kurse"); bus.onmessage = e => { if (e.data?.ask) { asked = Date.now(); tell(0); } }; } catch (e) {}
function tell(wait = 3000) { if (!bus || due && wait || Date.now() - asked > 75000) return;  // nur senden, wenn gerade jemand zuhört
  clearTimeout(due); due = setTimeout(() => { due = 0; bus.postMessage({p: FRESH}); }, wait); }
const syms = src => Object.values(rows).filter(r => r.src === src).map(r => r.sym);
const streams = src => "/stream?streams=" + syms(src).map(s => encodeURIComponent(s.toLowerCase()) + "@miniTicker").join("/");
function show(src, sym, now, before) {
  const row = rows[src + sym]; now = Number(now); before = Number(before);
  if (!row || !(now > 0)) return;
  FRESH[row.short] = [now, before]; row.next = [now, before]; row.at = Date.now(); tell();
  if (row.r.classList.contains("old") && !document.hidden) draw(row);  // der erste Kurs erscheint sofort
}
// Kurse kommen oft dutzendfach je Sekunde. Gezeichnet wird viermal je Sekunde, und nur, was sich sichtbar ändert.
const put = (e, text) => { if (e.textContent !== text) e.textContent = text; };
function paint(row, now, before) {
  put(row.a, price(now));
  if (before > 0) { const c = (now / before - 1) * 100; put(row.b, (c >= 0 ? "+" : "") + num(c, 2) + " %"); row.b.style.color = c >= 0 ? UP : DOWN; }
}
function draw(row) { if (!row.next) return; paint(row, ...row.next); row.next = null; row.r.classList.remove("old"); }
setInterval(() => document.hidden || Object.values(rows).forEach(draw), 250);
// Beim Öffnen steht sofort der letzte Stand dieses Geräts da, blass, bis der aktuelle Kurs kommt. Älter als ein Tag wird er nicht gezeigt.
const LAST = "halvora-kurse-letzte", recall = () => { try { return JSON.parse(localStorage.getItem(LAST)) || {}; } catch (e) { return {}; } };
function keep() {
  const o = recall(); let any = false;
  for (const row of Object.values(rows)) if (row.at) { o[row.short] = [...FRESH[row.short], row.at]; any = true; }
  if (any) try { localStorage.setItem(LAST, JSON.stringify(o)); } catch (e) {}
}
setTimeout(keep, 5000); setInterval(() => document.hidden || keep(), 30000); addEventListener("pagehide", keep);
const mini = src => m => { const d = m.data || m; if (d.e === "24hrMiniTicker") show(src, d.s, d.c, d.o); };
// Name, Adressen (bei Ausfall abwechselnd), Anmeldung, Auswertung. Alle Veränderungen beziehen sich auf die letzten 24 Stunden.
const SOURCES = {
  coinbase: ["Coinbase", () => ["wss://ws-feed.exchange.coinbase.com"], () => [{type: "subscribe", product_ids: syms("coinbase"), channels: ["ticker", "heartbeat"]}],
    m => m.type === "ticker" && show("coinbase", m.product_id, m.price, m.open_24h)],
  spot: ["Binance", () => ["wss://data-stream.binance.vision", "wss://stream.binance.com:9443"].map(h => h + streams("spot")), () => [], mini("spot")],
  future: ["Binance Futures", () => ["wss://fstream.binance.com/market" + streams("future")], () => [], mini("future")],
  hyper: ["Hyperliquid", () => ["wss://api.hyperliquid.xyz/ws"], () => syms("hyper").map(coin => ({method: "subscribe", subscription: {type: "activeAssetCtx", coin}})),
    m => m.data?.ctx && show("hyper", m.data.coin, m.data.ctx.midPx ?? m.data.ctx.markPx, m.data.ctx.prevDayPx)],
  bitget: ["Bitget", () => ["wss://ws.bitget.com/v2/ws/public"], () => [{op: "subscribe", args: syms("bitget").map(instId => ({instType: "SPOT", channel: "ticker", instId}))}],
    m => m.data?.[0]?.lastPr && show("bitget", m.data[0].instId, m.data[0].lastPr, m.data[0].open24h)]}, TITLE = {gecko: "CoinGecko", ...Object.fromEntries(Object.entries(SOURCES).map(([k, v]) => [k, v[0]]))};
// Die Datenströme melden sich erst beim nächsten Handel, bei ruhigen Coins dauert das bis zu einer Minute.
// Deshalb wird der aktuelle Kurs zusätzlich direkt abgefragt: beim Öffnen, bei Funkstille und solange ein Strom ausfällt.
const down = new Map(), busy = {}, tried = {};
async function ask(url, body) {
  const stop = new AbortController(), t = setTimeout(() => stop.abort(), 8000);
  try {
    const r = await fetch(url, {signal: stop.signal, ...(body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {})});
    if (!r.ok) throw Error(r.status); return await r.json();
  } finally { clearTimeout(t); }
}
const each = (list, job) => Promise.all(list.map(x => job(x).catch(() => 0)));
const day = (host, q) => ask(host + "/api/v3/ticker/24hr?type=MINI&" + q), VISION = "https://data-api.binance.vision";
const PRICES = {
  coinbase: put => each(syms("coinbase"), async s => { const j = await ask(`https://api.exchange.coinbase.com/products/${s}/stats`); put(s, j.last, j.open); }),
  spot: async put => {
    const q = "symbols=" + encodeURIComponent(JSON.stringify(syms("spot"))), add = j => put(j.symbol, j.lastPrice, j.openPrice);
    try { (await day(VISION, q).catch(e => { if (e.message === "400") throw e; return day("https://api.binance.com", q); })).forEach(add); }
    catch (e) { if (e.message === "400") await each(syms("spot"), async s => add(await day(VISION, "symbol=" + s))); }  // ein unbekannter Coin darf die übrigen nicht aufhalten
  },
  future: put => each(syms("future"), async s => { const j = await ask("https://fapi.binance.com/fapi/v1/ticker/24hr?symbol=" + s); put(s, j.lastPrice, j.openPrice); }),
  bitget: put => each(syms("bitget"), async s => { const j = (await ask("https://api.bitget.com/api/v2/spot/market/tickers?symbol=" + s)).data[0]; put(s, j.lastPr, j.open); }),
  hyper: put => {  // große Antworten, deshalb nur bei Ausfall des Datenstroms
    const s = syms("hyper"), kind = [[/^xyz:/, {type: "metaAndAssetCtxs", dex: "xyz"}], [/^@/, {type: "spotMetaAndAssetCtxs"}], [/^[^@:]+$/, {type: "metaAndAssetCtxs"}]];
    return each(kind.filter(([test]) => s.some(x => test.test(x))), async ([, body]) => {
      const [meta, all] = await ask("https://api.hyperliquid.xyz/info", body);
      all.forEach((c, i) => { const n = body.type[0] === "s" ? c.coin : meta.universe[i]?.name || "", id = body.dex && !n.includes(":") ? body.dex + ":" + n : n; if (s.includes(id)) put(id, c.midPx ?? c.markPx, c.prevDayPx); });
    });
  },
  // Für Coins, die an keiner der Börsen hier gehandelt werden
  gecko: async put => { for (const [id, x] of Object.entries(await ask("https://api.coingecko.com/api/v3/simple/price?vs_currencies=usd&include_24hr_change=true&ids=" + syms("gecko").join(",")))) put(id, x.usd, x.usd / (1 + (x.usd_24h_change || 0) / 100)); }};
const GEN = {};  // zählt mit, wenn sich die Liste einer Quelle ändert, Antworten auf die alte Liste sind dann überholt
async function fetchPrices(src) {
  const gen = GEN[src]; if (busy[src] === gen || !syms(src).length) return; busy[src] = gen; const t = tried[src] = Date.now(); let any = false;
  try { await PRICES[src]((sym, now, before) => { const row = rows[src + sym]; if (!row || !(Number(now) > 0)) return; any = true; if (!(row.at >= t)) show(src, sym, now, before); }); } catch (e) {}  // ein neuerer Kurs aus dem Strom geht vor
  if (busy[src] === gen) busy[src] = null; if (any && (quiet.delete(TITLE[src]) || foot0.textContent === "Verbinde …")) foot();
}
const mine = src => Object.values(rows).filter(r => r.src === src), since = r => Date.now() - (r.at || 0);
function fade(src) {  // blass wird ein Wert erst, wenn er wirklich alt ist, nicht schon bei jeder kurzen Unterbrechung
  const old = mine(src).filter(r => since(r) > 45000); old.forEach(r => r.r.classList.add("old"));
  if (old.length && !quiet.has(TITLE[src])) { quiet.add(TITLE[src]); foot(); }
}
setInterval(() => {
  if (document.hidden) return;
  for (const src of Object.keys(PRICES)) {
    if (!syms(src).length) continue;
    if (src === "gecko") { if (Date.now() - (tried[src] || 0) >= 12e4) fetchPrices(src); if (mine(src).some(r => since(r) > 6e5)) fade(src); continue; }
    const off = down.has(src) ? Date.now() - down.get(src) : 0, rest = Date.now() - (tried[src] || 0);
    if (off > 3000 ? rest >= (src === "hyper" ? 30000 : 10000) : src !== "hyper" && rest >= 30000 && mine(src).some(r => since(r) > 30000)) fetchPrices(src);
    if (off > 4000) fade(src);
  }
}, 2000);
function foot() {
  foot0.textContent = quiet.size ? "Keine aktuellen Kurse von " + [...quiet].join(", ") + ". Blasse Werte sind veraltet." : "Live in US-Dollar, Veränderung in 24 Stunden. Tippe auf einen Wert, um seinen Chart zu öffnen." + (syms("boerse").length ? " 3SIL: letzter Handel in Euro, 15 Minuten verzögert, Veränderung zum Vortag. Data by Sparcero." : "") + (syms("gecko").length ? " " + mine("gecko").map(r => r.short).join(", ") + ": von CoinGecko, alle zwei Minuten neu." : "");
}
const LINKS = {}, STOP = {}, fails = {};
function connect(src, turn = 0, gen = GEN[src]) {
  if (gen !== GEN[src] || !syms(src).length) return;
  const [name, address, sign, read] = SOURCES[src], urls = address(), hello = sign(), ws = new WebSocket(urls[turn % urls.length]);
  let last = Date.now(), over = false, got = false;
  const slow = setTimeout(() => got || ws.readyState === 1 && !hello.length || end(), 7000);  // hängt der Aufbau oder bleibt die Antwort auf die Anmeldung aus, neu versuchen
  ws.onopen = () => hello.forEach(h => ws.send(JSON.stringify(h)));
  ws.onmessage = e => {
    if (over) return; last = Date.now(); got = true; let m; try { m = JSON.parse(e.data); } catch (x) { return; }
    read(m); fails[src] = 0; down.delete(src);
    if (quiet.delete(name) || foot0.textContent === "Verbinde …") foot();
  };
  const end = () => {  // nur einmal je Verbindung, auch wenn das Handy das Schließen nicht meldet
    if (over) return; over = true; clearInterval(watch); clearTimeout(slow); try { ws.close(); } catch (x) {}
    if (!down.has(src)) { down.set(src, Date.now()); if (src !== "hyper") fetchPrices(src); }
    const n = fails[src] = (fails[src] || 0) + 1; setTimeout(() => connect(src, turn + 1, gen), n < 2 ? 300 : n < 4 ? 1500 : 5000);
  };
  const watch = setInterval(() => {
    if (Date.now() - last > 30000) end(); else if (src === "hyper" && ws.readyState === 1) ws.send('{"method":"ping"}'); else if (src === "bitget" && ws.readyState === 1) ws.send("ping");
  }, 10000);
  ws.onclose = end; LINKS[src] = () => Date.now() - last > 10000 && end();
  STOP[src] = () => { over = true; clearInterval(watch); clearTimeout(slow); try { ws.close(); } catch (x) {} };
}
// Nur die Quellen neu verbinden, bei denen sich etwas geändert hat. Beim Zusammenstellen wird kurz gewartet, falls noch mehr kommt.
const SUBS = {}; let later = 0;
function sync() { clearTimeout(later); if (Object.keys(SUBS).length) later = setTimeout(link, 500); else link(); }
function link() {
  for (const src of Object.keys(PRICES)) {
    const now = syms(src).sort().join(); if (SUBS[src] === now) continue;
    SUBS[src] = now; GEN[src] = (GEN[src] || 0) + 1; STOP[src]?.(); delete LINKS[src]; delete STOP[src]; down.delete(src); quiet.delete(TITLE[src]); fails[src] = 0;
    if (!now) continue; if (SOURCES[src]) connect(src); if (src !== "hyper") fetchPrices(src);
  }
  exchange(); if (foot0.textContent !== "Verbinde …" || !Object.keys(rows).length) foot();
}
// Zurück in der App: Das Handy hat die Verbindungen meist gekappt, ohne es zu melden. Also gleich neu holen statt auf die Prüfung zu warten.
let left = 0;
function back() {
  if (document.hidden) { left = Date.now(); keep(); return; }
  if (left && Date.now() - left < 5000) return; left = 0;
  Object.values(rows).forEach(r => r.src !== "boerse" && since(r) > 45000 && r.r.classList.add("old"));
  for (const s of Object.keys(PRICES)) { if (s !== "hyper") fetchPrices(s); LINKS[s]?.(); }
}
document.addEventListener("visibilitychange", back); addEventListener("online", back); addEventListener("pageshow", e => e.persisted && back());
// Börsenkurse kommen vom Halvora-Server über ein verstecktes Feld der Seite, verzögert und in Euro
const board = () => { try { const t = parent.document.querySelector(".hv-boerse")?.textContent; return t ? JSON.parse(t) : null; } catch (e) { return null; } };
function exchange() {
  const q = board()?.q, row = Object.values(rows).find(r => r.src === "boerse"); if (!q || !row) return;
  row.a.textContent = price(q.p) + " €"; row.r.classList.toggle("old", Date.now() / 1000 - q.t > 5 * 86400); row.r.title = `${row.short} im Chart öffnen. Letzter Handel ${new Date(q.t * 1000).toLocaleString("de-DE", {dateStyle: "short", timeStyle: "short"})}, ${q.v}`;
  if (q.b) { const c = (q.p / q.b - 1) * 100; row.b.textContent = (c >= 0 ? "+" : "") + num(c, 2) + " %"; row.b.style.color = c >= 0 ? UP : DOWN; }
}
build();
// Änderungen aus anderen Fenstern, aus dem Coin-Check oder dem Portfolio
addEventListener("storage", e => { if (e.key === LISTS) { backup(); build(); if (editing) edit(); } else if (e.key === "halvora-portfolio") build(); });
addEventListener("message", e => {
  if (e.origin !== SHELL || e.data?.halvora !== "listen-data") return; let o; try { o = JSON.parse(e.data.data); } catch (x) {}
  if ((o?.changed || 0) > (lists().changed || 0)) { try { localStorage.setItem(LISTS, e.data.data); } catch (x) {} build(); } else backup();
});
shell({halvora: "listen-get"});

// ---- Liste anpassen: suchen, hinzufügen, entfernen, verschieben
const box = document.getElementById("mine"), rest = document.getElementById("rest"), find = document.getElementById("q");
const press = (cls, text, label, act) => { const b = el("button", cls, text); b.setAttribute("aria-label", label); b.title = label; b.onclick = act; return b; };
function item(c, ...more) { const z = el("div", "z"), n = el("div", "n"); z.dataset.k = c.short; n.append(el("b", "", c.short), el("span", "", c.name)); z.append(logo(c), n, ...more); return z; }
const toggle = k => { const l = chosen(); choose(l.includes(k) ? l.filter(x => x !== k) : [...l, k]); edit(); };
function edit() {
  const list = chosen(), t = find.value.trim().toLowerCase(), at = document.getElementById("e").scrollTop; box.replaceChildren(); rest.replaceChildren();
  if (t) {
    const hits = Object.values(INFO).filter(c => c.short.toLowerCase().includes(t) || c.name.toLowerCase().includes(t)).sort((a, b) => b.short.toLowerCase().startsWith(t) - a.short.toLowerCase().startsWith(t));
    rest.append(...hits.map(c => item(c, list.includes(c.short) ? press("on", "✓", c.short + " entfernen", () => toggle(c.short)) : press("add", "+", c.short + " hinzufügen", () => toggle(c.short)))));
    if (!hits.length) rest.append(el("div", "none", "Nichts gefunden. Zur Wahl stehen die 100 größten Kryptowährungen ohne Stablecoins sowie einige Aktien und Rohstoffe.")); return;
  }
  box.append(el("div", "h x", "Deine Liste (" + list.length + ")"));
  for (const group of Object.keys(ALL)) {
    const own = list.filter(k => INFO[k].group === group); if (!own.length) continue; const g = el("div"); g.className = "own";
    g.append(...own.map(k => { const m = press("m", "", k + " verschieben: ziehen oder Pfeiltasten"), z = item(INFO[k], press("", "×", k + " entfernen", () => toggle(k))); z.prepend(m); move(m, z, g); return z; })); box.append(el("div", "h", group), g);
  }
  const w = el("div", "w"), fav = (lists().fav || []).filter(k => INFO[k] && !list.includes(k));
  if (fav.length) w.append(press("", "Watchlist dazu (" + fav.length + ")", "Alle Favoriten aus dem Coin-Check hinzufügen", () => { choose([...chosen(), ...fav]); edit(); }));
  if (Array.isArray(lists().kurse)) w.append(press("", "Standardliste", "Eigene Auswahl verwerfen und die Standardliste zeigen", () => { choose(null); edit(); })); if (w.childElementCount) box.append(w);
  rest.append(el("div", "h x", "Hinzufügen"));
  for (const group of Object.keys(ALL)) { const free = ALL[group].map(x => x[0]).filter(k => !list.includes(k)); if (free.length) rest.append(el("div", "h", group), ...free.map(k => item(INFO[k], press("add", "+", k + " hinzufügen", () => toggle(k))))); }
  document.getElementById("e").scrollTop = at;
}
const order = () => choose([...box.querySelectorAll(".own .z")].map(z => z.dataset.k));
function move(m, z, g) {
  m.onpointerdown = e => {
    e.preventDefault(); m.setPointerCapture(e.pointerId); z.classList.add("up"); let y = e.clientY;
    const go = e => {
      let d = e.clientY - y; const next = z.nextElementSibling, prev = z.previousElementSibling;
      if (next && d > next.offsetHeight / 2) { y += next.offsetHeight; next.after(z); } else if (prev && d < -prev.offsetHeight / 2) { y -= prev.offsetHeight; prev.before(z); }
      z.style.transform = `translateY(${e.clientY - y}px)`; const s = document.getElementById("e"), r = s.getBoundingClientRect(); if (e.clientY > r.bottom - 50) { s.scrollTop += 8; y -= 8; } else if (e.clientY < r.top + 50 && s.scrollTop) { s.scrollTop -= 8; y += 8; }
    }, stop = () => { m.onpointermove = m.onpointerup = m.onpointercancel = null; z.classList.remove("up"); z.style.transform = ""; order(); };
    m.onpointermove = go; m.onpointerup = m.onpointercancel = stop;
  };
  m.onkeydown = e => { const up = e.key === "ArrowUp", to = up ? z.previousElementSibling : e.key === "ArrowDown" ? z.nextElementSibling : null; if (!to) return; e.preventDefault(); up ? to.before(z) : to.after(z); order(); m.focus(); };
}
find.oninput = edit;
document.getElementById("edit").onclick = e => { editing = !editing; e.target.textContent = editing ? "Fertig" : "Anpassen"; document.getElementById("ttl").textContent = editing ? "Kurse wählen" : "Aktuelle Kurse"; if (editing) { find.value = ""; edit(); document.getElementById("e").scrollTop = 0; } panel(true); };
exchange(); const early = setInterval(() => { exchange(); if (board()?.q) clearInterval(early); }, 300); setTimeout(() => clearInterval(early), 60000); setInterval(() => document.hidden || exchange(), 4000);
</script>
"""


def watchlist():
    usual = [x[0] for items in markets().values() for x in items]
    page = WATCHLIST
    for mark, value in (("ALL", catalog()), ("USUAL", usual)):
        page = page.replace(f"/*{mark}*/", json.dumps(value, ensure_ascii=False).replace("</", "<\\/"))
    return page.replace("/*LOGO*/", LOGOS)


def portfolio(rates):
    """Eigenes Portfolio. Läuft ganz im Browser des Besuchers, der Server bekommt die Buchungen nie zu sehen. rates: US-Dollar je Euro."""
    r = rates.dropna()
    weekly = r[r.index >= "2013-01-01"].resample("W").last().dropna() if len(r) else r
    fx = [[int(t.timestamp() // 86400), round(float(v), 4)] for t, v in weekly.items() if t <= r.index[-1]]
    page = (Path(__file__).parent / "portfolio.html").read_text(encoding="utf-8")
    hues = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
    for mark, value in (("LIST", json.dumps(catalog(), ensure_ascii=False)), ("LOGO", LOGOS), ("FX", json.dumps(fx)), ("HUES", json.dumps(hues))):
        page = page.replace(f"/*{mark}*/", value.replace("</", "<\\/"))
    return page


def coins(rows):
    """Tabelle im Coin-Check. Sortierung und Spalten merkt sich der Browser des Besuchers."""
    page = (Path(__file__).parent / "coins.html").read_text(encoding="utf-8")
    source = {x[0]: x[2:4] for x in catalog()["Krypto"]}
    rows = rows + [{"k": c["k"], "name": c["name"], "id": c["id"]} for c in coinlist.COINS]
    rows = [{**r, "src": source[r["k"]][0], "sym": source[r["k"]][1]} for r in rows if r["k"] in source]
    logos = {k: v for k, v in json.loads(LOGOS).items() if k in {x["k"] for x in rows}}
    for mark, value in (("ROWS", rows), ("LOGO", logos)):
        page = page.replace(f"/*{mark}*/", json.dumps(value, ensure_ascii=False).replace("</", "<\\/"))
    return page


def hero(price):
    """Große Variante für die Startseite. Bis zur ersten Live-Meldung steht dort der letzte Tagesschluss."""
    return (HTML.replace("#p{font-size:30px", "#p{font-size:52px;line-height:1.15;letter-spacing:-.02em").replace("#c{font-size:14px}", "#c{font-size:17px}")
            .replace('<div class="l">BTC live (USD, Coinbase)</div>', '<div class="l">Bitcoin in USD</div>')
            .replace('<div id="p">…</div>', f'<div id="p">{price}</div>').replace(">Verbinde …<", ">Letzter Tagesschluss<"))


VISIT = """
<style>body{margin:0;font:15px/1.4 -apple-system,"Segoe UI",Roboto,sans-serif;color:#b4bdcc;background:transparent;overflow:hidden}#v{display:flex;flex-wrap:wrap;gap:10px}
#v>*{flex:1 1 300px;box-sizing:border-box;border:1px solid #273142;border-radius:14px;background:#121924;padding:11px 15px;text-align:left;font:inherit;color:inherit;min-height:46px}
button{cursor:pointer;display:flex;gap:10px;align-items:baseline;white-space:nowrap}button:hover{border-color:#6ea8fe}button::after{content:"";margin-left:auto;align-self:center;width:7px;height:7px;border:solid #5f6b7d;border-width:2px 2px 0 0;transform:rotate(45deg)}
b{color:#fff;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}.up{color:#3fb68b}.down{color:#ee7178}</style><div id="v"></div>
<script>
const now = {t: Date.now(), price: __PRICE__, score: __SCORE__}, key = "halvora-visit", H12 = 432e5, box = document.getElementById("v"), LIVE = {};
const de = (x, n = 2) => x.toLocaleString("de-DE", {minimumFractionDigits: n, maximumFractionDigits: n}).replace("-", "−"), sign = x => (x > 0 ? "+" : "") + de(x, 1) + " %";
const add = (e, ...kids) => { e.append(...kids); return e; }, el = (t, c = "", s = "") => Object.assign(document.createElement(t), {className: c, textContent: s});
let mine = null, seen = null;
function fit() { try { const w = frameElement.closest(".st-key-visit"), h = box.childElementCount ? box.offsetHeight : 0; w.parentElement.style.display = h ? "" : "none"; if (h) for (let p = frameElement, i = 0; p !== w; p = p.parentElement, i++) { p.style.setProperty("height", i ? "auto" : h + "px", "important"); p.style.minHeight = 0; } } catch (e) {} }
// Beides bleibt im Browser des Besuchers, jeder sieht nur seinen eigenen Stand
function portfolio() {
  let etp = null; try { etp = JSON.parse(parent.document.querySelector(".hv-boerse").textContent).q; } catch (e) {}
  let S, last; try { S = JSON.parse(localStorage.getItem("halvora-portfolio")); last = JSON.parse(localStorage.getItem("halvora-portfolio-kurse")) || {}; } catch (e) {}
  if (!S?.tx?.length) return;
  const eur = last.eur && now.t - last.t < 864e5 ? last.eur : __EUR__, own = {}; let v = 0, day = 0, before = 0;
  for (const x of S.tx) own[x.a] = (own[x.a] || 0) + (x.t === "sell" ? -x.q : x.q);
  for (const [a, q] of Object.entries(own)) {
    if (q < 1e-12) continue;
    const m = S.manual?.[a], p = a === "EUR" ? [eur, eur] : a === "USDT" || a === "USDC" ? [1, 1] : a === "3SIL" && etp ? [etp.p * eur, now.t / 1000 - etp.t > 86400 ? etp.p * eur : etp.b ? etp.b * eur : null] : LIVE[a] || last.p?.[a] || (m ? [m.c === "EUR" ? m.p * eur : m.p, null] : null);
    if (!p) return; v += q * p[0]; day += q * (p[0] - (p[1] || p[0])); before += q * (p[1] || p[0]);
  }
  if (!v) return;
  const k = S.cur === "EUR" ? 1 / eur : 1, c = day / before * 100;
  if (!mine) { mine = el("button"); mine.onclick = () => [...parent.document.querySelectorAll("a")].find(a => new URL(a.href, parent.location.href).pathname.replace(/[/]$/, "").endsWith("/portfolio"))?.click(); box.prepend(mine); }
  mine.replaceChildren(el("span", "", "Dein Portfolio"), el("b", "", S.hide ? "•••••" : de(v * k) + (S.cur === "EUR" ? " €" : " $")), el("span", c > 0 ? "up" : c < 0 ? "down" : "", sign(c) + " heute")); fit();
}
try {
  const old = JSON.parse(localStorage.getItem(key) || "{}"), same = old.now && now.t - old.now.t < H12; seen = same ? old.before : old.now;
  if (!same) localStorage.setItem(key, JSON.stringify({now, before: old.now || null}));
  if (seen) {
    const m = (now.price / seen.price - 1) * 100, a = Math.round(seen.score), b = Math.round(now.score);
    box.append(add(el("div"), "Seit letztem Besuch: Bitcoin ", el("b", m > 0 ? "up" : m < 0 ? "down" : "", sign(m)), ", Risiko ", el("b", "", a === b ? "unverändert " + b : a + " → " + b)));
  }
} catch (e) {}
try { let wait = 0; const bus = new BroadcastChannel("halvora-kurse"); bus.onmessage = e => { if (!e.data?.p) return; Object.assign(LIVE, e.data.p); if (!wait) wait = setTimeout(() => { wait = 0; portfolio(); }, 400); }; bus.postMessage({ask: 1}); setInterval(() => bus.postMessage({ask: 1}), 30000); } catch (e) {}
// In der App-Hülle liegt eine Kopie, falls der Speicher hier geleert wurde
const SHELL = "https://analysetool.github.io";
addEventListener("message", e => { if (e.origin !== SHELL || e.data?.halvora !== "portfolio-data" || !e.data.data) return; try { const o = JSON.parse(e.data.data), h = JSON.parse(localStorage.getItem("halvora-portfolio") || "{}"); if (Array.isArray(o.tx) && (o.changed || 0) > (h.changed || 0)) localStorage.setItem("halvora-portfolio", e.data.data); } catch (x) {} portfolio(); });
try { if (top !== parent) top.postMessage({halvora: "portfolio-get"}, SHELL); } catch (e) {}
portfolio(); fit(); addEventListener("resize", fit);
</script>"""


def visit(price, score, eur):
    """Persönliche Zeile der Startseite: eigenes Portfolio und Veränderung seit dem letzten Besuch. Ohne beides verschwindet sie."""
    return VISIT.replace("__PRICE__", f"{price:.2f}").replace("__SCORE__", f"{score:.1f}").replace("__EUR__", f"{eur:.4f}")
