import gc
import base64
import logging
import os
import re
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st
from plotly.subplots import make_subplots

import answers
import boerse
import charts
import checks
import coinlist
import data
import extra
import feargreed
import indicators
import liquidity
import risk
import rotation
import signals
import social
import sparplan
import ticker

# Online (Streamlit Cloud) dürfen Besucher weder den Key ändern noch Abrufe auslösen
HOSTED = Path("/mount/src").exists() or os.environ.get("HALVORA_HOSTED") == "1"
try:
    os.environ["KOTE_KEY"] = str(st.secrets["KOTE_KEY"])
except (KeyError, FileNotFoundError):
    pass
try:
    os.environ["SPARCERO_KEY"] = str(st.secrets["SPARCERO_KEY"])
except (KeyError, FileNotFoundError):
    pass
BRAND = Path(__file__).parent / "brand"
if not BRAND.exists():  # online dürfen alle Dateien auch ohne Unterordner liegen
    BRAND = BRAND.parent
st.set_page_config(page_title="Halvora", page_icon=str(BRAND / "mark.png"), layout="wide")
st.logo(str(BRAND / "logo.svg"), size="large", icon_image=str(BRAND / "mark.svg"))

# Logo beim Öffnen: bleibt stehen, bis die Seite fertig berechnet ist
INTRO = (BRAND / "intro.html").read_text(encoding="utf-8").replace("Daten werden geladen …", "")
intro, note, opened = st.empty(), st.empty(), 0  # beide Plätze gibt es immer, sonst rutscht beim Seitenwechsel alles darunter und lädt neu
if "opened" in st.session_state:
    intro = None
else:
    opened = time.time()
    intro.html(INTRO)
st.session_state.opened = True
# Die Kursleiste kommt zuerst, damit sie schon lädt, während noch das Logo zu sehen ist
st.html(ticker.PANEL_CSS)
quotes = st.container(key="quotes")
with quotes:
    st.iframe(ticker.watchlist(), height=600)


def tell(text):
    """Fortschritt unter dem Logo. Eigenes Element, damit die Animation nicht jedes Mal neu beginnt."""
    if intro:
        note.html('<style>[data-testid="stElementContainer"]:has(.hv-note){position:absolute!important;height:0}</style>'
                  f'<div class="hv-note" style="position:fixed;left:0;right:0;top:calc(50% + min(64vw,540px)*.107 + 6px);z-index:10000000;text-align:center;color:#8b96a8;font-size:14px">{text}</div>')


def intro_done(wait=True):
    """Der Browser blendet das Logo selbst aus. Der Server wartet nicht, die Seite baut sich schon dahinter auf."""
    global intro
    if intro:
        left = max(0, 1.1 - (time.time() - opened)) if wait else 0
        note.html('<style>[data-testid="stElementContainer"]:has(.hv-note){position:absolute!important;height:0}'
                  f'.hv-intro{{pointer-events:none;animation:hv-out .3s {left:.2f}s both}}</style><i class="hv-note" hidden></i>')
        intro = None


# Die volle Vorlage von Plotly enthält Stile für rund 40 Diagrammarten und wird für jedes Diagramm kopiert und geprüft. Gebraucht wird nur das Layout.
pio.templates["halvora"] = go.layout.Template(layout=pio.templates["plotly_dark"].layout) if "halvora" not in pio.templates else pio.templates["halvora"]
pio.templates.default = "halvora"
RISK = risk.SCALE
BLUE, GREY = "#6ea8fe", "#8b96a8"
COLOR = {answers.GOOD: "green", answers.MID: "yellow", answers.BAD: "red", answers.NONE: "gray"}
MISSING = [("RHODL Ratio", "nur bei kostenpflichtigen Anbietern gefunden"),
           ("Illiquid, Liquid und Highly Liquid Supply", "Eigenentwicklung von Glassnode, kostenpflichtig"),
           ("Entity-Adjusted-Werte, Accumulation Trend Score", "Glassnode, kostenpflichtig. Ersatz: Bestand großer Adressen"),
           ("Liquidation Clusters", "keine kostenlose Quelle angebunden"),
           ("CME Futures Basis", "keine kostenlose offizielle Schnittstelle angebunden"),
           ("Beiträge auf X", "Zähl-Abfrage bei X ist kostenpflichtig"),
           ("YouTube-Aufrufe und Abonnenten", "YouTube liefert keine Historie und erlaubt eigene Scores nur mit Genehmigung. Ersatz: YouTube-Suche"),
           ("Reddit", "Reddit beendet den offenen Datenzugang im März 2027"),
           ("TikTok", "Zugang nur für genehmigte Forschung, sonst kostenpflichtig"),
           ("Gold, Global Liquidity, Bitcoin Dominance", "noch nicht angebunden")]


def fmt(x, digits=2):
    return "keine Daten" if pd.isna(x) else f"{x:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def built(name):
    """Änderungszeit einer Datei. Gehört zum Zwischenspeicher, damit ein Update ohne Neustart sichtbar wird."""
    return (Path(__file__).parent / name).stat().st_mtime


CODE = max(p.stat().st_mtime for p in Path(__file__).parent.glob("*.py"))


def auto(x):
    return fmt(x, 0 if abs(x) >= 1000 else 4 if abs(x) < 0.1 else 2)


def stale(hours=3):
    """Alle Quellen liefern Tageswerte, öfter zu laden kostet nur Rechenzeit. Fehlen die wichtigsten Daten, folgt nach 10 Minuten ein neuer Versuch."""
    db = Path(data.DB)
    if not db.exists() or not data.has_social():
        return True
    age = time.time() - db.stat().st_mtime
    return age > hours * 3600 or age > 600 and not data.usable()


@st.cache_resource
def update_lock():
    return threading.Lock()


def refresh(force=False):
    """Geladen wird immer im Hintergrund. Gewartet wird nur, wenn es noch keine Daten gibt oder jemand den Knopf drückt."""
    lock = update_lock()
    if lock.acquire(blocking=False):  # lädt schon jemand, wird auf dessen Ergebnis gewartet
        def work():
            try:
                data.update()
            except Exception:
                logging.exception("Aktualisierung fehlgeschlagen")
            finally:
                Path(data.DB).touch()  # verhindert eine Neulade-Schleife
                lock.release()
        threading.Thread(target=work, daemon=True).start()
    if data.usable() and not force:
        return
    with st.spinner("Lade und prüfe Daten …"):
        while lock.locked():
            waited = time.time() - opened if opened else 0
            tell(data.PROGRESS["text"] + ("<br>Nach einer Pause dauert das etwas länger, bitte lass die Seite offen." if waited > 15 else ""))
            time.sleep(0.5)


def period(s, key, spans=(1, 4), default="Alles"):
    names = {"1 Jahr" if n == 1 else f"{n} Jahre": n for n in spans}
    years = names.get(st.segmented_control("Zeitraum", [*names, "Alles"], default=default, required=True, key=key))
    return s[s.index >= s.index[-1] - pd.DateOffset(years=years)] if years else s


def touch():
    """Am Handy würde das Aufziehen mit dem Finger das Scrollen der Seite blockieren."""
    return bool(re.search("Mobi|Android|iPhone|iPad", st.context.headers.get("User-Agent") or ""))


def slim(fig):
    """Gleiche Darstellung, weniger Daten: Tage ohne Uhrzeit, Zahlen mit sieben statt sechzehn Stellen, lückenlose Tage nur als Beginn und Schritt."""
    def small(v):
        if isinstance(v, (np.ndarray, pd.Series, pd.Index)):
            v = np.asarray(v)
            if v.dtype.kind == "M" and v.ndim == 1 and len(v) and (v == v.astype("datetime64[D]")).all():
                return np.datetime_as_string(v, unit="D").tolist()
            if v.dtype == np.float64:
                return v.astype(np.float32)
        return v

    for t in fig._data:
        x = np.asarray(t["x"]) if isinstance(t.get("x"), (np.ndarray, pd.Series, pd.Index)) else np.empty(0)
        if t.get("type") == "scatter" and x.dtype.kind == "M" and x.ndim == 1 and len(x) > 60 and (np.diff(x) == np.timedelta64(1, "D")).all():
            t.update(x0=str(x[0].astype("datetime64[D]")), dx=864e5)
            del t["x"]
        for box, keys in ((t, ("x", "y", "customdata")), (t.get("marker"), ("color", "size"))):
            for k in keys:
                if isinstance(box, dict) and k in box:
                    box[k] = small(box[k])


def tinted(fig, line, value, size, name, hover, note=None, **where):
    """Kurslinie, gefärbt nach einem Wert von 0 bis 100. Tage gleicher Farbe werden zu einem Strich zusammengefasst:
    rund 30 Striche statt tausender einzelner Punkte, das zeichnet der Browser um ein Vielfaches schneller."""
    y, v, x = line.to_numpy(float), value.to_numpy(float), line.index.to_numpy()
    level, k = np.empty(len(v), int), None
    for i, z in enumerate(v):  # die Stufe wechselt erst, wenn der Wert sie klar verlässt, sonst zerfällt die Linie bei jeder kleinen Schwankung
        if z != z:
            k = -1
        elif k is None or k < 0 or not k * 3 - 1.5 <= z <= k * 3 + 4.5:
            k = int(min(max(z // 3, 0), 32))
        level[i] = k
    start = np.r_[0, np.flatnonzero(np.diff(level)) + 1]
    stop = np.r_[start[1:] + 1, len(y)]  # jeder Strich reicht bis zum nächsten, damit keine Lücken bleiben
    fig.add_scatter(x=line.index, y=line, mode="lines", name=name, customdata=note, hovertemplate=hover, line=dict(color="#46536a", width=1.2), showlegend=False, **where)
    for k in np.unique(level[start]):
        runs = [(a, b) for a, b in zip(start, stop) if level[a] == k]
        at = np.concatenate([np.r_[a:b, b - 1] for a, b in runs])  # der doppelte letzte Tag wird zur Trennstelle
        gap = np.cumsum([b - a + 1 for a, b in runs]) - 1
        part = y[at]
        part[gap] = np.nan
        fig.add_scatter(x=x[at], y=part, mode="lines", line=dict(color=GREY if k < 0 else risk.color(k * 3 + 1.5), width=size), hoverinfo="skip", showlegend=False, **where)
    edge = (line.index[-1] - line.index[0]) * .025
    fig.update_xaxes(range=[line.index[0] - edge, line.index[-1] + edge])


@st.cache_resource(show_spinner=False, max_entries=60)
def _still(stand, code, name, choice, phone, _draw):
    _draw()


@st.cache_resource(show_spinner=False, max_entries=60)
def _once(stand, code, name, _make):
    return _make()


def once(name, make):
    """Ein Rechenergebnis je Datenstand, danach für alle Besucher. Es darf nur gelesen werden."""
    return _once(KEY, CODE, name, make)


def still(draw, *choice):
    """Baut einen Teil der Seite einmal je Datenstand und Auswahl und zeigt ihn danach allen Besuchern ohne neue Rechnung.
    Nur für Teile ohne Knöpfe, die allein von den Tagesdaten und der übergebenen Auswahl abhängen."""
    _still(KEY, CODE, draw.__qualname__, choice, touch(), draw)


def columns(fig, s, shade, name, label):
    """Tagesbalken im unteren Feld. Bei langen Zeiträumen je Farbe eine Fläche statt tausender einzelner Balken, das sieht gleich aus und zeichnet viel schneller."""
    look = dict(name=name, customdata=label, hovertemplate="%{customdata}", showlegend=False, row=2, col=1)
    if len(s) <= 500:
        fig.add_bar(x=s.index, y=s, marker=dict(color=shade, line_width=0), **look)
        return
    shade, days = pd.Series(shade, s.index), pd.date_range(s.index[0], s.index[-1])
    for color in shade.value_counts().index:  # seltene Farben zuletzt, damit sie oben liegen
        fig.add_scatter(x=days, y=s.where(shade == color).reindex(days).fillna(0), mode="lines", line=dict(width=1, color=color, shape="hvh"), fill="tozeroy", fillcolor=color, hoverinfo="skip", showlegend=False, row=2, col=1)
    fig.add_scatter(x=s.index, y=s, mode="lines", line=dict(width=0, color=GREY), **look)
    fig.add_hline(y=0, line=dict(color=shade.mode()[0], width=1.5), row=2, col=1)  # verdeckt die Nulllinien der einzelnen Farben


def show(fig, height=420, grid=True, zoom=False):
    if zoom:
        fig.update_layout(dragmode=False if touch() else "zoom")
    if height == "stretch":  # Höhe kommt vom umgebenden Kasten
        fig.update_layout(margin=dict(l=8, r=8, t=12, b=8))
    else:
        fig.update_layout(height=height, margin=dict(l=8, r=8, t=28, b=8))
    fig.update_layout(separators=",.", dragmode=False if height == "stretch" else fig.layout.dragmode,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      hovermode="x unified", legend=dict(orientation="h", y=1.08))
    fig.update_xaxes(gridcolor="#1f2835")
    fig.update_yaxes(gridcolor="#1f2835" if grid else "rgba(0,0,0,0)")
    slim(fig)
    st.plotly_chart(fig, width="stretch", height="stretch" if height == "stretch" else "content", config={"displayModeBar": False, "doubleClick": "reset"})
    if zoom and not touch():
        st.caption("🔍 Mit der Maus einen Bereich aufziehen, um hineinzuzoomen. Doppelklick zeigt wieder alles.")


def card(col, label, value, note=None, state=None):
    with col.container(border=True, height="stretch"):
        st.metric(label, value)
        if state:
            st.badge(state, color=COLOR[state])
        if note:
            st.caption(note)


def gauge(value, zones=risk.ZONES, label="Risk-Score"):
    z = risk.zone(value)
    gradient = ",".join(f"{c} {x * 100:.0f}%" for x, c in risk.SCALE)
    names = "".join(f'<div style="flex:1;text-align:center;font-size:13px;color:{"#e7ebf2" if i == z else GREY}">{n}</div>' for i, (_, _, n) in enumerate(zones))
    st.html(f'<div style="display:flex;align-items:baseline;gap:14px"><span style="font-size:52px;font-weight:600;line-height:1.1">{value:.0f}</span>'
            f'<span style="font-size:20px;color:{risk.color(value)}">{zones[z][2]}</span><span style="color:{GREY}">{label}, 0 bis 100</span></div>'
            f'<div style="position:relative;margin:14px 0 6px"><div style="height:14px;border-radius:7px;background:linear-gradient(90deg,{gradient})"></div>'
            f'<div style="position:absolute;top:-5px;left:calc({min(max(value, 0), 100):.1f}% - 2px);width:4px;height:24px;border-radius:2px;background:#fff"></div></div>'
            f'<div style="display:flex">{names}</div>')


HEAD = ["Bitcoin ist historisch günstig.", "Bitcoin ist eher günstig.", "Bitcoin ist weder günstig noch teuer.",
        "Bitcoin wird langsam teuer.", "Der Markt ist überhitzt."]
def dial(value):
    """Halbrunde Anzeige von Dunkelblau (0) bis Rot (100)."""
    z, arc = risk.zone(value), ",".join(f"{c} {x * 180:.0f}deg" for x, c in risk.SCALE)
    st.html(f'<div class="hm-dial"><div style="position:absolute;left:0;top:0;width:300px;height:300px;border-radius:50%;background:conic-gradient(from 270deg,{arc},transparent 180deg);'
            f'-webkit-mask:radial-gradient(circle,transparent 124px,#000 125px,#000 149px,transparent 150px);mask:radial-gradient(circle,transparent 124px,#000 125px,#000 149px,transparent 150px)"></div>'
            f'<div style="position:absolute;left:0;top:150px;width:300px;height:0;transform:rotate({min(max(value, 0), 100) * 1.8:.1f}deg)">'
            f'<div style="position:absolute;left:-4px;top:-3px;width:36px;height:6px;border-radius:3px;background:#fff;box-shadow:0 0 0 3px #121924"></div></div>'
            f'<div style="position:absolute;left:0;right:0;top:50px;text-align:center"><div style="font-size:66px;font-weight:600;line-height:1;letter-spacing:-.03em">{value:.0f}</div>'
            f'<div style="font-size:19px;font-weight:600;color:{risk.color(value)};margin-top:4px">{risk.ZONES[z][2]}</div>'
            f'<div style="font-size:13px;color:{GREY}">Risk-Score, 0 bis 100</div></div></div>')


def tiles():
    """Höchstens vier Antworten, nur mit vorhandenen Daten: Frage, Antwort, Beleg, Farbe, Ziel."""
    ma, good, bad, mid = e.price.rolling(200).mean().iloc[-1], "#3fb95f", "#e5383b", "#e7ebf2"
    up, gap = answers.trend(f), (f["price"] / ma - 1) * 100
    out = [("Wohin geht der Trend?", "Aufwärts" if up >= 75 else "Abwärts" if up <= 25 else "Unklar", f"{fmt(abs(gap), 0)} % {'über' if gap >= 0 else 'unter'} dem 200-Tage-Schnitt",
            good if up >= 75 else bad if up <= 25 else mid, "chart")]
    lth, flow = answers.now(e, "lth_change"), answers.now(e, "netflow")
    if not pd.isna(lth):
        out.append(("Was machen Langzeithalter?", "Sie kaufen" if lth > 0 else "Sie verkaufen", f"{answers.de(lth, 0, True)} BTC in 30 Tagen", good if lth > 0 else bad, "indikatoren"))
    elif not pd.isna(answers.now(e, "supply_profit_pct")):
        share = answers.now(e, "supply_profit_pct")
        out.append(("Wer ist im Gewinn?", f"{fmt(share, 0)} % der Coins", "Frühere Tiefs: um 50\u00a0%", good if share < 60 else bad if share > 95 else mid, "indikatoren"))
    elif not pd.isna(flow):
        out.append(("Wohin fließen die Coins?", "Weg von Börsen" if flow < 0 else "Zu den Börsen", f"{answers.de(flow, 0, True)} BTC in 30 Tagen", good if flow < 0 else bad, "indikatoren"))
    if not pd.isna(fear):
        out.append(("Wie ist die Stimmung?", feargreed.name(fear), f"{fear:.0f} von 100", risk.color(fear), "stimmung"))
    out.append(("Wo im Zyklus?", f"{fmt(f['dd'], 0)} %".replace("-", "−"), f"seit dem Hoch vor {(e.index[-1] - f['ath']).days}\u00a0Tagen", mid, "zyklus"))
    return out


HOME_CSS = """<style>[data-testid="stMainBlockContainer"]{padding-top:var(--top,3.6rem)!important;padding-bottom:1.5rem!important;max-width:1240px}
.st-key-hero{border:1px solid #273142;border-radius:20px;padding:22px 26px 18px;background:radial-gradient(90% 130% at 88% 0%,__GLOW__26 0%,transparent 62%),#121924;gap:10px}
.st-key-hero [data-testid="stHorizontalBlock"]{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:20px;align-items:center}.st-key-hero [data-testid="stColumn"]{width:auto!important;min-width:0!important}
.hm-h{font-size:clamp(25px,2.1vw,38px);font-weight:600;line-height:1.15;letter-spacing:-.02em}.hm-dial{position:relative;width:300px;height:166px;margin:0 auto;overflow:hidden;zoom:.9}
.hm-p{font-size:16px;line-height:1.5;color:#c3ccd9;border-top:1px solid #232e3e;padding-top:12px}.hm-p b{color:#fff;font-weight:600}
.st-key-visit{gap:0}.st-key-visit>*{flex:none!important}.st-key-visit [data-testid="stPageLink"]{display:none}.st-key-visit>*:not(:has(iframe)){display:none}
.st-key-tiles [data-testid="stHorizontalBlock"]{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;align-items:stretch}.st-key-tiles [data-testid="stColumn"]{width:auto!important;min-width:0!important}
.st-key-tiles [class*="st-key-tile_"]{flex:1 0 auto;position:relative;height:auto;border:1px solid #273142;border-radius:16px;background:#121924;padding:13px 16px;gap:0;transition:border-color .15s,background .15s}[class*="st-key-tile_"]:hover{border-color:#6ea8fe;background:#151e2b}
.st-key-tiles [data-testid="stColumn"]{display:flex}.st-key-tiles [data-testid="stColumn"]>div{flex:1 1 auto;min-width:0}.st-key-tiles [data-testid="stColumn"] [data-testid="stLayoutWrapper"]{flex:1 0 auto}[class*="st-key-tile_"] *{position:static!important}
[class*="st-key-tile_"]>*:has([data-testid="stPageLink"]){height:0;min-height:0;overflow:visible}.st-key-tiles [class*="st-key-tile_"] [data-testid="stPageLink"] a{position:absolute!important;inset:0;background:none!important;border-radius:16px}[class*="st-key-tile_"] [data-testid="stPageLink"] a>*{opacity:0}
.st-key-visit iframe{display:block}.hm-t{padding-bottom:9px}.hm-t small{display:block;color:#8b96a8;font-size:13px;line-height:1.4;padding-right:14px}.hm-t b{display:block;font-size:clamp(18px,1.65vw,23px);font-weight:600;line-height:1.4;letter-spacing:-.01em}.hm-t span{display:block;font-size:14px;line-height:1.4;color:#b4bdcc}
.hm-t::after{content:"";position:absolute;right:15px;top:19px;width:7px;height:7px;border:solid #5f6b7d;border-width:2px 2px 0 0;transform:rotate(45deg)}
.st-key-years{border:1px solid #273142;border-radius:16px;background:#121924;padding:13px 16px 8px;gap:2px}.hm-y{display:flex;flex-wrap:wrap;gap:2px 14px;align-items:baseline;font-size:16px;font-weight:600}.hm-y span{font-size:14px;font-weight:400;color:#8b96a8}.hm-y i{display:inline-block;width:70px;height:6px;border-radius:3px;margin:0 7px;vertical-align:middle;background:linear-gradient(90deg,__SCALE__)}
.st-key-hm_chart{height:clamp(200px,calc(100vh - 545px - var(--top,3.6rem)),460px)!important;flex:none!important;overflow:hidden}.st-key-hm_chart>div,.st-key-hm_chart [data-testid="stFullScreenFrame"],.st-key-hm_chart [data-testid="stPlotlyChart"]{height:100%!important;min-height:0!important}
@media(max-width:900px){[data-testid="stMainBlockContainer"]{padding-top:4rem!important}}
@media(max-width:767px){.st-key-hero{padding:18px 16px 14px;border-radius:18px}.st-key-hero [data-testid="stHorizontalBlock"]{grid-template-columns:minmax(0,1fr);gap:6px}.st-key-tiles [data-testid="stHorizontalBlock"]{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}[class*="st-key-tile_"]{padding:12px 13px}
.hm-h{font-size:27px}.hm-t b{font-size:18px}.hm-t span{font-size:13.5px}.hm-p{font-size:15px}.st-key-hm_chart{height:230px!important}}</style>"""


def today():
    z = risk.zone(score)
    st.html(HEAD_CSS + HOME_CSS.replace("__GLOW__", risk.color(score)).replace("__SCALE__", ",".join(c for _, c in risk.SCALE)))
    past = once("outcome", lambda: risk.outcome(e.price, R["score"], risk.TRAIN_END)).iloc[z]
    with st.container(key="hero"):
        a, b = st.columns([3, 2])
        with a:
            st.html(f'<div class="hm-h">{HEAD[z]}</div>')
            st.iframe(ticker.hero(fmt(e.price.iloc[-1], 0)), height=118)
        with b:
            dial(score)
        if past.Tage:
            st.html(f'<div class="hm-p">Nach ähnlichen Tagen stand der Kurs seit 2019 <b>in {fmt(past.iloc[3], 0)}\u00a0% der Fälle ein Jahr später höher</b> ({past.Phasen}\u00a0{"Phase" if past.Phasen == 1 else "Phasen"}).'
                    + (" Das Tief kann trotzdem noch kommen." if z <= 1 else "") + "</div>")
    with st.container(key="visit"):
        st.iframe(ticker.visit(e.price.iloc[-1], score, raw.DEXUSEU.dropna().iloc[-1] if "DEXUSEU" in raw and raw.DEXUSEU.notna().any() else 1.1), height=56)
        st.page_link(PAGES["portfolio"])  # unsichtbar, darüber öffnet die Zeile das Portfolio
    items = tiles()
    with st.container(key="tiles"):
        for i, (col, (ask, answer, why, color, target)) in enumerate(zip(st.columns(len(items)), items)):
            with col.container(key=f"tile_{i}"):
                st.html(f'<div class="hm-t"><small>{ask}</small><b style="color:{color}">{answer}</b><span>{why}</span></div>')
                st.page_link(PAGES[target], label=f"{ask} Mehr dazu")
    with st.container(key="years"):
        still(four_years)
    old = (pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - e.index[-1]).days
    stand = f"Auswertung vom {e.index[-1]:%d.%m.%Y}"
    st.caption((f":orange[{stand}, nicht aktuell]" if old > 2 else stand) + ". Vergangenes muss sich nicht wiederholen, keine Anlageberatung.")
    with st.container(key="legal_home", horizontal=True, gap="small"):
        for k in ("impressum", "datenschutz"):
            st.page_link(PAGES[k])


def four_years():
    price = e.price[e.index[-1] - pd.DateOffset(years=4):]
    r = R["score"].reindex(price.index)
    fig = go.Figure()
    tinted(fig, price, r, 3.4, "Kurs", "%{y:,.0f} USD, Risiko %{customdata}<extra></extra>", r.round(0))
    fig.update_yaxes(type="log", tickvals=[10000, 20000, 40000, 80000, 160000, 320000], tickformat=",.0f")
    fig.update_xaxes(tickformat="%m/%Y", hoverformat="%d.%m.%Y")
    st.html('<div class="hm-y">Vier Jahre auf einen Blick<span>günstig<i></i>teuer</span></div>')
    with st.container(key="hm_chart"):
        show(fig, "stretch")


def analysis_page():
    """Kurzbericht: Fazit, was danach geschah, Kursmarken, Pro und Contra, Veränderung."""
    line = L["score"].dropna()
    liquid = line.iloc[-1] if len(line) and (e.index[-1] - line.index[-1]).days <= 14 else np.nan
    level, up = answers.value_level(score), bool(f["above"])
    title, meaning = answers.VERDICT[level, up]
    past = once("situations", lambda: answers.situations(e.price, R["score"], risk.TRAIN_END))
    here, every = past[level, up], past["alle"]
    st.html("""<style>.an-c{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.an-k{border:1px solid #273142;border-radius:12px;padding:14px 16px}
.an-k small,.an-m small,.an-l small{display:block;color:#8b96a8;font-size:13px;line-height:1.4}.an-k b{display:block;font-size:20px;font-weight:600;line-height:1.5}
.an-m{display:grid;grid-template-columns:88px 1fr 1fr;gap:8px}.an-m>div{border-radius:10px;padding:10px 14px;background:#151c27}.an-m .h{background:none;color:#8b96a8;font-size:14px;padding:4px 0;align-self:center}
.an-m b{font-size:22px;font-weight:600;line-height:1.3}.an-m .on{outline:2px solid #fff;outline-offset:-1px}
.an-l{display:grid;grid-template-columns:1fr auto auto;gap:0 22px;align-items:center}.an-l>div{padding:10px 0;border-top:1px solid #1f2835;height:100%;box-sizing:border-box;display:flex;flex-direction:column;justify-content:center}
.an-l .name{white-space:nowrap}.an-l .n{text-align:right;font-variant-numeric:tabular-nums;font-weight:600;white-space:nowrap}.an-l .g{text-align:right;color:#8b96a8;font-variant-numeric:tabular-nums;white-space:nowrap}
.an-l .now{background:#6ea8fe;color:#0e131a;font-weight:600;border:0}.an-l .now.a{border-radius:8px 0 0 8px;padding-left:12px;margin-left:-12px}.an-l .now.z{border-radius:0 8px 8px 0;padding-right:12px;margin-right:-12px;color:#0e131a}
.an-l .now.n{margin:0 -22px;padding:10px 22px}
@media(max-width:700px){.an-c{grid-template-columns:1fr}.an-m{grid-template-columns:58px 1fr 1fr;gap:6px}.an-m>div{padding:9px 10px}.an-l{gap:0 12px}.an-l .now.n{margin:0 -12px;padding:10px 12px}}</style>"""
            f'<div style="font-size:clamp(26px,3.2vw,38px);font-weight:600;line-height:1.2;letter-spacing:-.01em">{title}</div>'
            f'<div style="font-size:18px;line-height:1.5;margin-top:10px">{meaning}</div>')
    gap = (f["price"] / e.price.rolling(200).mean().iloc[-1] - 1) * 100
    cards = [("Nächste Wochen: der Trend", ("Rückenwind", COLD) if up and f["ma50"] else ("Gegenwind", HOT) if not up and not f["ma50"] else ("Unklar", "#e7ebf2"),
              f"Der Kurs liegt {fmt(abs(gap), 0)} % {'über' if gap > 0 else 'unter'} dem 200-Tage-Schnitt, und der {'steigt' if f['rising'] else 'fällt'}."),
             ("Nächste Monate: die Liquidität", ("Keine Daten", GREY) if pd.isna(liquid) else ("Rückenwind", COLD) if liquid < 45 else ("Gegenwind", HOT) if liquid >= 55 else ("Neutral", "#e7ebf2"),
              "Zurzeit nicht aktuell." if pd.isna(liquid) else f"Liquidity-Risk {liquid:.0f} von 100. {'Geld ist reichlich da.' if liquid < 45 else 'Geld ist knapp.' if liquid >= 55 else 'Weder viel noch wenig Geld.'} Das wirkte seit 2023 schwächer als früher."),
             ("Nächste Jahre: die Bewertung", ("Rückenwind", COLD) if level == 0 else ("Gegenwind", HOT) if level == 2 else ("Neutral", "#e7ebf2"),
              f"Risk-Score {score:.0f} von 100. " + ("Nahe früherer Tiefs." if score < 20 else "Günstiger als meistens." if level == 0 else "Näher an früheren Hochs." if level == 2 else "In der Mitte der Spanne."))]
    st.html('<div class="an-c">' + "".join(f'<div class="an-k"><small>{t}</small><b style="color:{c}">{w}</b><div style="font-size:14px;line-height:1.5">{x}</div></div>' for t, (w, c), x in cards) + "</div>")

    st.subheader("Was nach solchen Lagen geschah")
    if here[365]["n"]:
        near, far = here[90], here[365]
        compare = lambda x, y: "besser als sonst" if x - y > 5 else "schlechter als sonst" if y - x > 5 else "kaum anders als sonst"
        st.write(f"Bitcoin war schon in **{here['Phasen']} Phasen** seit 2019 in dieser Lage. **Drei Monate später** stand der Kurs in {fmt(near['plus'], 0)} % der Fälle höher, {compare(near['plus'], every[90]['plus'])} ({fmt(every[90]['plus'], 0)} %). "
                 f"**Ein Jahr später** waren es {fmt(far['plus'], 0)} %, {compare(far['plus'], every[365]['plus'])} ({fmt(every[365]['plus'], 0)} %).")
        st.write(f"In drei Monaten lag das Ergebnis meist zwischen {signed(near['tief'])} und {signed(near['hoch'])}.")
    else:
        st.write("Für diese Lage gibt es seit 2019 noch keinen abgeschlossenen Vergleich.")

    def cell(i, on):
        x, y = past[i, on], every[365]["plus"]
        if not x[365]["n"]:
            return f'<div class="{"on" if (i, on) == (level, up) else ""}"><small>Noch kein Ergebnis</small></div>'
        color = COLD if x[365]["plus"] > y + 5 else HOT if x[365]["plus"] < y - 5 else "#e7ebf2"
        return f'<div class="{"on" if (i, on) == (level, up) else ""}"><b style="color:{color}">{x[365]["plus"]:.0f} %</b><small>Mittel {signed(x[365]["mitte"])}, {x["Phasen"]} Phase{"n" if x["Phasen"] != 1 else ""}</small></div>'
    st.html('<div class="an-m"><div class="h"></div><div class="h">Abwärtstrend</div><div class="h">Aufwärtstrend</div>' +
            "".join(f'<div class="h">{n}</div>{cell(i, False)}{cell(i, True)}' for i, (_, _, n) in enumerate(answers.VALUE)) + "</div>")
    st.caption("So oft stand Bitcoin ein Jahr später höher, weiß umrandet ist die heutige Lage. Günstig: Risk-Score unter 40. Teuer: ab 60. Aufwärtstrend: Kurs über dem 200-Tage-Schnitt. "
               "Nur Daten seit März 2019, das sind sehr wenige Phasen.")

    st.subheader("Wichtige Kursmarken")
    marks, p = answers.levels(e, f), f["price"]
    rows, placed = "", False
    here_row = f'<div class="now a">Kurs beim letzten Tagesschluss</div><div class="n now">{fmt(p, 0)} USD</div><div class="g now z">Heute</div>'
    for name, x, why in marks:
        if x < p and not placed:
            rows, placed = rows + here_row, True
        rows += f'<div>{name}<small>{why}</small></div><div class="n">{fmt(x, 0)} USD</div><div class="g">{signed((x / p - 1) * 100)}</div>'
    st.html(f'<div class="an-l">{rows if placed else rows + here_row}</div>')

    st.subheader("Was dafür und was dagegen spricht")
    points = answers.arguments(e, f, score, liquid, signals.durations(e.price)[0])
    for col, good, head, color in zip(st.columns(2, gap="large"), (True, False), ("Für steigende Kurse", "Für fallende Kurse"), (COLD, HOT)):
        mine = [x for x in points if x[0] == good]
        col.html(f'<div style="font-weight:600;color:{color};font-size:17px;margin-bottom:4px">{head}</div>' + ("".join(
            f'<div style="padding:10px 0;border-top:1px solid #1f2835"><div style="font-weight:600;font-size:15px">{t}</div><div style="font-size:14px;color:#a9b4c4;line-height:1.45">{w}</div></div>' for _, t, w in mine) or "Zurzeit nichts Deutliches."))

    st.subheader("Was sich in 30 Tagen verändert hat")
    ago, rows = e.index[-1] - pd.Timedelta(days=30), ""
    social_line = S["score"].dropna()
    for name, s, text, less, more in (("Kurs (USD)", e.price, lambda v: fmt(v, 0), "gefallen", "gestiegen"), ("Risk-Score", R["score"], lambda v: f"{v:.0f}", "günstiger", "teurer"),
                                      ("Liquidity-Risk", L["score"], lambda v: f"{v:.0f}", "mehr Geld", "weniger Geld"), ("Social-Risk", social_line, lambda v: f"{v:.0f}", "weniger Hype", "mehr Hype"),
                                      ("Fear & Greed", mood, lambda v: f"{v:.0f}", "mehr Angst", "weniger Angst" if mood.iloc[-1:].lt(47).any() else "mehr Gier")):
        s = s.dropna()
        if len(s) < 60 or (e.index[-1] - s.index[-1]).days > 7:
            continue
        old, new = s.asof(ago), s.iloc[-1]
        step = (new / old - 1) * 100 if name == "Kurs (USD)" else new - old
        word = "kaum verändert" if abs(step) < 5 else more if step > 0 else less
        rows += f'<div class="name">{name}</div><div class="n">{text(old)} → {text(new)}</div><div class="g">{word}</div>'
    st.html(f'<div class="an-l">{rows}</div>')
    state, answer, why, _ = answers.risk(e, f)
    with st.expander("Wie hoch ist das Risiko eines weiteren großen Rückgangs?"):
        st.write(f"**{answer}** {why}")
    with st.expander("Wie entsteht diese Analyse?"):
        st.write("- **Feste Regeln, keine KI und keine Vorhersage.** Dieselben Daten ergeben immer denselben Text.\n"
                 "- **Das Fazit** kombiniert Bewertung (Risk-Score) und Trend (200-Tage-Schnitt).\n"
                 f"- **Zyklusphase nach Halvora:** {answers.PHASES[ph[0]]}. {ph[1]}\n"
                 "- **Langzeithalter und Whales** fehlen, solange Umbuchungen der Börsen die Daten verzerren.")
    st.caption(f"Auswertung vom {e.index[-1]:%d.%m.%Y}. Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")


END = 1460  # Tage im Zyklusvergleich, vier Jahre
PAST, NOW = "#5d6a7e", "#ffffff"  # Früheres bleibt grau, nur der jetzige Zyklus sticht hervor


def signed(v):
    return "0 %" if round(v) == 0 else f"{v:+.0f} %".replace("-", "−")


def bars(col, title, names, values, text):
    """Frühere Zyklen als graue Balken, der jetzige hervorgehoben darunter."""
    with col:
        st.markdown(f"**{title}**")
        fig = go.Figure(go.Bar(x=values, y=names, orientation="h", text=text, textposition="outside", cliponaxis=False, textfont=dict(size=14, color="#e7ebf2"),
                               marker=dict(color=[PAST] * (len(values) - 1) + [BLUE], cornerradius=4), hovertemplate="%{y}: %{text}<extra></extra>"))
        fig.update_xaxes(visible=False, range=[0, max(values) * 1.3])
        fig.update_layout(bargap=.35, dragmode=False, hovermode="closest")
        fig.update_yaxes(autorange="reversed", type="category", tickfont=dict(size=13))
        show(fig, 200, grid=False)


def pick_window(key, spans, lo, hi, around, unit="Tage"):
    """Ausschnitt wählen. spans: Name -> (von, bis) oder None für alles. Liefert (von, bis) oder None."""
    name = st.pills("Ausschnitt", [*spans, "Eigener"], default=next(iter(spans)), required=True, key=key)
    if name != "Eigener":
        return spans[name]
    a, b = st.slider(f"{unit} von und bis", lo, hi, around, key=key + "_own", format="DD.MM.YYYY" if hasattr(lo, "year") else None)
    return (a, b) if a < b else None


def fit_log(fig, series, window, row=None):
    """Senkrechte Achse an den sichtbaren Ausschnitt anpassen."""
    parts = [s[(s.index >= window[0]) & (s.index <= window[1])].dropna() for s in series]
    parts = [p for p in parts if len(p)]
    if parts:
        a, b = np.log10(min(p.min() for p in parts)), np.log10(max(p.max() for p in parts))
        pad = max((b - a) * .07, .01)
        fig.update_yaxes(range=[a - pad, b + pad], **({"row": row, "col": 1} if row else {}))


def multiple_axis(fig, percent, wide=False):
    """Vielfache des Startkurses beschriften, als Prozent oder als 2x. Die Teilung passt sich beim Zoomen an."""
    steps = [k / 1000 for k in range(50, 2000)] + [k / 100 for k in range(200, 3000)] + list(range(30, 1001))
    name = (lambda v: f"{round((v - 1) * 100, 1):+g} %".replace("+0 %", "0 %").replace("-", "−").replace(".", ",")) if percent else (lambda v: f"{v:g}x".replace(".", ","))
    fig.update_yaxes(type="log", tickformat=".3f", labelalias={f"{v:.3f}".replace(".", ","): name(v) for v in steps}, **({"dtick": "D2"} if wide else {"nticks": 9}))


def band(past, lo=0, hi=1):
    """Spanne und Mitte früherer Verläufe, nur solange mindestens zwei Daten haben."""
    d = pd.DataFrame(past)
    d = d[d.notna().sum(axis=1) >= min(2, d.shape[1])]
    return d.quantile(lo, axis=1), d.median(axis=1), d.quantile(hi, axis=1)


def band_chart(past, now, show_text, middle=False):
    """Eine Linie für heute, eine graue Fläche für früher. show_text formt Werte für die Anzeige um."""
    low, mid, high = band(past, *((.25, .75) if middle else ()))
    fig = go.Figure()
    fig.add_scatter(x=high.index, y=high, line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=low.index, y=low, fill="tonexty", fillcolor="rgba(139,150,168,.20)", line=dict(width=0), name="Spanne früher",
                    customdata=[f"{show_text(a)} bis {show_text(b)}" for a, b in zip(low, high)], hovertemplate="%{customdata}")
    fig.add_scatter(x=mid.index, y=mid, name="Mitte früher", line=dict(color="#a9b4c4", width=1.6, dash="dot"), customdata=[show_text(v) for v in mid], hovertemplate="%{customdata}")
    fig.add_scatter(x=now.index, y=now, name="Jetzt", line=dict(color=NOW, width=2.6), customdata=[show_text(v) for v in now], hovertemplate="%{customdata}")
    fig.add_scatter(x=[now.index[-1]], y=[now.iloc[-1]], mode="markers", showlegend=False, hoverinfo="skip", marker=dict(size=11, color=BLUE, line=dict(color="#0e131a", width=2)))
    fig.update_layout(dragmode=False)
    return fig


def cycle_overview():
    still(overview_facts)
    ath, last, first = e.price.idxmax(), e.index[-1], pd.Timestamp("2011-01-01")
    st.subheader("Alle Zyklen auf einen Blick")
    st.caption("Rötlich hinterlegt: vom Hoch bis zum Tief. Gepunktete Linien: Halving, dann entstehen nur noch halb so viele neue Bitcoin.")
    window = pick_window("zoom_overview", {"Alles": None, "8 Jahre": (last - pd.Timedelta(days=2922), last), "4 Jahre": (last - pd.Timedelta(days=1461), last), "Seit dem Hoch": (min(ath, last - pd.Timedelta(days=60)) - pd.Timedelta(days=30), last),
                                       "3 Monate": (last - pd.Timedelta(days=91), last)}, first.date(), last.date(), ((last - pd.Timedelta(days=730)).date(), last.date()), "Zeitraum")
    still(lambda: overview_chart(window), str(window))


COMPARE = {"Hoch": ("Top", "Bottom", "Tiefs", "dem Hoch"), "Tief": ("Bottom", "Top", "Hochs", "dem Tief"), "Halving": ("Halving", "Top", "Hochs", "dem Halving")}


CYCLE_COLORS = ["#d9668f", "#c7801f", "#2fa58f", "#a07be8"]  # feste Farbe je Zyklus, der laufende ist weiß


def overview_chart(window):
    ath, falls, first = e.price.idxmax(), signals.durations(e.price)[0], pd.Timestamp("2011-01-01")
    price = e.price[first:].dropna()
    dd = ((e.price / e.price.cummax() - 1) * 100).reindex(price.index)
    fig = make_subplots(rows=2, shared_xaxes=True, row_heights=[.68, .32], vertical_spacing=.05)
    fig.add_scatter(x=price.index, y=price, name="Kurs", line=dict(color=NOW, width=1.7), hovertemplate="%{y:,.0f} USD", showlegend=False)
    fig.add_scatter(x=dd.index, y=dd, name="Unter dem Hoch", fill="tozeroy", fillcolor="rgba(110,168,254,.25)", line=dict(color=BLUE, width=1.2), hovertemplate="%{y:.0f} %", showlegend=False, row=2, col=1)
    for x, y in [*falls, (ath, e.index[-1])]:
        fig.add_vrect(x0=x, x1=y, fillcolor="#e5383b", opacity=.2, line_width=0, layer="below", row="all", col=1)
    for h in signals.HALVINGS:
        fig.add_vline(x=pd.Timestamp(h), line=dict(color="#8b96a8", width=1, dash="dot"), row="all", col=1)
    fig.update_yaxes(type="log", tickformat=",.0f", ticksuffix=" $", nticks=7, row=1, col=1)
    fig.update_yaxes(nticks=4, ticksuffix=" %", range=[-100, 3], row=2, col=1)
    fig.update_xaxes(tickformatstops=[dict(dtickrange=[None, "M1"], value="%d.%m.%y"), dict(dtickrange=["M1", "M11"], value="%m/%Y"), dict(dtickrange=["M12", None], value="%Y")])
    if window:
        window = [pd.Timestamp(x) for x in window]
        fig.update_xaxes(range=window)
        fit_log(fig, [price], window, row=1)
        part = dd[window[0]:window[1]].dropna()
        if len(part):
            fig.update_yaxes(range=[part.min() * 1.08 - 1, min(part.max() * .92 + 1, 3)], row=2, col=1)
    show(fig, 520, zoom=True)
    st.caption("Oben der Kurs, unten der Abstand zum jeweils letzten Allzeithoch. Oben bedeutet gleicher Abstand gleiche Prozente.")
    with st.expander("Alle Hochs und Tiefs als Tabelle"):
        rows = [("Rückgang", x, y) for x, y in falls] + [("Anstieg", x, y) for x, y in signals.durations(e.price)[1]]
        st.dataframe(pd.DataFrame([{"Art": k, "Von": x.date(), "Bis": y.date(), "Tage": (y - x).days, "Veränderung (%)": round((e.price[y] / e.price[x] - 1) * 100)}
                                   for k, x, y in sorted(rows, key=lambda r: r[1], reverse=True)]), hide_index=True, width="stretch",
                     column_config={k: st.column_config.DateColumn(format="DD.MM.YYYY") for k in ("Von", "Bis")})


def overview_facts():
    ath, falls = e.price.idxmax(), signals.durations(e.price)[0]
    low = e.price[ath:].idxmin()
    days, deep = (e.index[-1] - ath).days, (e.price[low] / e.price[ath] - 1) * 100
    old = [((y - x).days, (e.price[y] / e.price[x] - 1) * 100, f"{x.year}" + ("" if x.year == y.year else f" bis {y.year}")) for x, y in falls]
    d, t = [x[0] for x in old], [x[1] for x in old]
    st.subheader("Wo stehen wir?")
    st.write("Der Kurs steht **auf dem Allzeithoch**." if days == 0 else
             f"Der Kurs steht **{abs(f['dd']):.0f} % unter dem Allzeithoch** vom {ath:%d.%m.%Y}. Das ist {days} Tag{'e' if days > 1 else ''} her.")
    if days >= 30:
        longer, deeper = days > max(d), deep < max(t)
        st.write(("Der jetzige Rückgang läuft schon **länger**, als frühere bis zu ihrem Tief brauchten" if longer else f"Frühere Rückgänge brauchten **{min(d)} bis {max(d)} Tage** bis zu ihrem Tief") +
                 (", ging bisher aber **weniger tief**." if longer and not deeper else ", und erreicht inzwischen die Tiefe früherer Bärenmärkte." if longer else "." if deeper else ". Bisher ging es auch weniger tief als damals.") +
                 f" Der tiefste Schlusskurs war am {low:%d.%m.%Y}, {(low - ath).days} Tage nach dem Hoch, bei {fmt(e.price[low], 0)} USD. Ob das schon das Tief war, weiß man erst im Nachhinein.")
        a, b = st.columns(2, gap="large")
        names = [x[2] for x in old] + ["Jetzt"]
        bars(a, "Dauer in Tagen (früher: bis zum Tief)", names, d + [days], [f"{x}" for x in d] + [f"{days} bisher"])
        bars(b, "Größter Verlust ab dem Hoch", names, [-x for x in t] + [max(-deep, 1)], [f"−{-x:.0f} %" for x in t] + [f"−{-deep:.0f} % bisher"])


def near_today(day, edge, start=None):
    spans = {"Alles": None, "Rund um heute": (max(day - 180, 0), min(day + 180, edge)), "Nah heran": (max(day - 45, 0), min(day + 45, edge))}
    if start is not None:
        new_year = day - e.index[-1].dayofyear  # Tag im Zyklus, an dem das laufende Jahr begann
        if new_year >= 0 and day - new_year >= 14:
            spans["Seit Jahresbeginn"] = (new_year, day)
    return spans


def cycle_ytd(single):
    """Seit Jahresbeginn: das laufende Jahr gegen die Jahre an derselben Stelle im Vier-Jahres-Rhythmus."""
    ys, this = signals.years(e.price), e.index[-1].year
    old = [y for y in range(this - 12, this, 4) if y in ys]
    now, day = ys[this], int(ys[this].index[-1])
    if single:
        return ytd_long(ys, old, this, day)
    window = pick_window("zoom_ytd", {"Ganzes Jahr": None, "Bis heute": (1, max(day, 20))}, 1, 366, (max(day - 120, 1), min(day + 30, 366)), "Tag im Jahr")
    fig = band_chart({str(y): ys[y] for y in old}, now, signed)
    drawn = [now, *(ys[y] for y in old)]
    fig.add_hline(y=0, line=dict(color=GREY, width=1))
    fig.add_vline(x=day, line=dict(color="#8b96a8", width=1, dash="dot"))
    first = pd.date_range(f"{this}-01-01", periods=12, freq="MS")
    fig.update_xaxes(tickvals=[d.dayofyear for d in first], ticktext=MONTHS, range=window or [1, 366])
    part = pd.concat([x[(x.index >= (window or (1, 366))[0]) & (x.index <= (window or (1, 366))[1])] for x in drawn])
    pad = max((part.max() - part.min()) * .06, 1)
    fig.update_yaxes(ticksuffix=" %", range=[part.min() - pad, part.max() + pad])
    then = {y: ys[y][ys[y].index <= day].iloc[-1] for y in old}
    st.write(f"**Seit Jahresbeginn steht Bitcoin bei {signed(now.iloc[-1])}.** Am selben Tag waren es " + ", ".join(f"{y} {signed(v)}" for y, v in then.items()) + ".")
    show(fig, 480, zoom=True)
    st.dataframe(pd.DataFrame([{"Jahr": str(y), "Bis zum selben Tag": signed(ys[y][ys[y].index <= day].iloc[-1]), "Tiefster Stand": signed(ys[y].min()), "Höchster Stand": signed(ys[y].max()),
                                "Ganzes Jahr": "läuft noch" if y == this else signed(ys[y].iloc[-1])} for y in [this, *reversed(old)]]), hide_index=True, width="stretch")
    st.caption(f"Gerechnet ab dem letzten Tagesschluss des Vorjahres. Verglichen wird mit {', '.join(map(str, old[:-1]))} und {old[-1]}, weil diese Jahre an derselben Stelle im Vier-Jahres-Rhythmus standen. "
               "So wenige Jahre lassen keine Vorhersage zu.")


def ytd_long(ys, old, this, day):
    """Jahre im Vergleich ab dem 1. Januar, bei früheren Zyklen mit den drei Jahren danach."""
    color = dict(zip(old, CYCLE_COLORS[-len(old):]))
    chosen = st.pills("Jahre auswählen", [*old, this], selection_mode="multi", default=[*old[-2:], this], key="ytd_years")
    if not chosen:
        return st.info("Wähle mindestens ein Jahr aus.")
    full = 4 * 365 + 1
    window = pick_window("zoom_ytd_long", {"Mit 3 Folgejahren": None, "Nur das Jahr": (1, 366), "Bis heute": (1, max(day, 20))}, 1, full, (max(day - 180, 1), min(day + 360, full)), "Tag seit Jahresbeginn")
    lines = {}
    for y in [*old, this]:
        p = e.price[f"{y}-01-01":f"{y + 3}-12-31"].dropna()
        lines[y] = pd.Series(p.to_numpy() / e.price[:f"{y - 1}-12-31"].dropna().iloc[-1], index=(p.index - pd.Timestamp(y, 1, 1)).days + 1), p.index
    text = lambda v: signed((v - 1) * 100)
    fig, drawn = go.Figure(), []
    for y in sorted(chosen):
        s, dates = lines[y]
        drawn.append(s)
        fig.add_scatter(x=s.index, y=s, name=f"{y}, jetzt" if y == this else str(y), line=dict(color=NOW if y == this else color[y], width=2.8 if y == this else 1.9),
                        customdata=[f"{text(v)} ({d:%d.%m.%Y})" for v, d in zip(s, dates)], hovertemplate="%{customdata}")
    fig.add_hline(y=1, line=dict(color=GREY, width=1))
    fig.add_vline(x=day, line=dict(color="#8b96a8", width=1, dash="dot"), annotation=dict(text="Heute", font=dict(color="#a9b4c4"), yanchor="bottom", y=0, xanchor="right" if window and day > sum(window) / 2 else "left"))
    lo, hi = window or (1, full)
    if hi - lo <= 400:
        first = [d for d in pd.date_range(f"{this}-01-01", periods=48, freq="MS") if lo <= (d - pd.Timestamp(this, 1, 1)).days + 1 <= hi]
        fig.update_xaxes(tickvals=[(d - pd.Timestamp(this, 1, 1)).days + 1 for d in first], ticktext=[MONTHS[d.month - 1] for d in first], range=[lo, hi])
    else:
        fig.update_xaxes(tickvals=[(pd.Timestamp(this + k, 1, 1) - pd.Timestamp(this, 1, 1)).days + 1 for k in range(5)], ticktext=["Beginn", "1 Jahr", "2 Jahre", "3 Jahre", "4 Jahre"], range=[lo, hi + 12])
    part = pd.concat([x[(x.index >= lo) & (x.index <= hi)] for x in drawn])
    multiple_axis(fig, True)
    edge = np.log10([part.min(), part.max()])
    pad = max((edge[1] - edge[0]) * .06, .01)
    fig.update_yaxes(range=[edge[0] - pad, edge[1] + pad])
    at = lambda y, d: text(lines[y][0][lines[y][0].index <= d].iloc[-1])
    st.write(f"**Seit Jahresbeginn steht Bitcoin bei {at(this, day)}.** Am selben Tag waren es " + ", ".join(f"{y} {at(y, day)}" for y in old) + ".")
    show(fig, 480, zoom=True)
    ends = [(pd.Timestamp(this + k, 1, 1) - pd.Timestamp(this, 1, 1)).days for k in range(1, 5)]
    st.dataframe(pd.DataFrame([{"Jahr": str(y), "Bis zum selben Tag": at(y, day), **{n: at(y, d) if lines[y][0].index[-1] >= d else "läuft noch" if k == 0 else "offen" for k, (n, d) in enumerate(zip(("Ende des Jahres", "1 Jahr später", "2 Jahre später", "3 Jahre später"), ends))}}
                               for y in [this, *reversed(old)]]), hide_index=True, width="stretch")
    st.caption(f"Alle Werte ab dem letzten Tagesschluss des Vorjahres. Verglichen wird mit {', '.join(map(str, old[:-1]))} und {old[-1]}, weil diese Jahre an derselben Stelle im Vier-Jahres-Rhythmus standen. "
               "Früher folgte darauf jeweils ein neues Hoch, so wenige Zyklen lassen aber keine Vorhersage zu.")


def cycle_single(pick, kind, goal, since, lines):
    """Frei wählbare Zyklen übereinander, dazu der Stand am selben Tag."""
    lines = lines[-5:]
    # Nach einem Hoch nennt man meist das Jahr des Rückgangs: Auf das Hoch vom Dezember 2017 folgte der Bärenmarkt 2018
    names = [f"{d.year + (d.month >= 9)} (Hoch {d:%m/%Y})" if kind == "Top" else f"{pick} {d:%m/%Y}" for _, d, _, _ in lines]
    colors = [*CYCLE_COLORS[-(len(lines) - 1):], NOW]
    chosen = st.pills("Zyklen auswählen", names, selection_mode="multi", default=names[-3:], key="cycles_" + pick)
    if not chosen:
        return st.info("Wähle mindestens einen Zyklus aus.")
    percent, day = kind == "Top", lines[-1][2].index[-1]
    text = (lambda v: signed((v - 1) * 100)) if percent else (lambda v: fmt(v, 1 if v < 10 else 0) + "x")
    edge = max(END, day)
    window = pick_window("zoom_single_" + pick, near_today(day, edge, lines[-1][1]), 0, int(edge), (max(day - 180, 0), min(day + 180, int(edge))))
    fig, rows, drawn = go.Figure(), [], []
    for name, color, (_, start, s, live) in zip(names, colors, lines):
        if name not in chosen:
            continue
        s = s[s.index <= edge]
        drawn.append(s)
        fig.add_scatter(x=s.index, y=s, name=name.split(" (")[0] + (", jetzt" if live else ""), line=dict(color=color, width=2.8 if live else 1.9), customdata=[text(v) for v in s], hovertemplate="%{customdata}")
        after = [t for t in signals.turns(e.price, goal) if t > start]
        if after:
            end = (min(after) - start).days
            if end in s.index:
                fig.add_scatter(x=[end], y=[s[end]], mode="markers", showlegend=False, hoverinfo="skip", marker=dict(size=11, color=color, line=dict(color="#0e131a", width=2)))
        rows.append({"Zyklus": name, "Start": start.date(), "Kurs am Start (USD)": round(e.price[start]), f"Am Tag {day}": text(s[s.index <= day].iloc[-1]) if s.index[-1] >= day - 7 else "",
                     "Tief" if percent else "Hoch": f"{text(s[end])} nach {end} Tagen" if after and end in s.index else "noch offen"})
    if lines[-1][2] is not None:
        fig.add_vline(x=day, line=dict(color="#8b96a8", width=1, dash="dot"))
        fig.add_annotation(x=day, y=0, yref="paper", yanchor="bottom", xanchor="right" if day > END * .7 and not window else "left", xshift=-5 if day > END * .7 and not window else 5, text="Heute", showarrow=False, font=dict(size=13, color="#a9b4c4"))
    multiple_axis(fig, percent)
    fig.update_xaxes(title=f"Tage seit {since}")
    if window:
        fig.update_xaxes(range=window)
        fit_log(fig, drawn, window)
    show(fig, 500, zoom=True)
    st.caption(f"Alle gewählten Zyklen starten am selben Punkt. Die Punkte markieren {'das Tief' if percent else 'das Hoch'} des jeweiligen Zyklus" + (", die Jahreszahl das Jahr des Rückgangs nach dem Hoch." if percent else ". 2x bedeutet verdoppelt."))
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={"Start": st.column_config.DateColumn(format="DD.MM.YYYY"), "Kurs am Start (USD)": st.column_config.NumberColumn(format="localized")})
    st.caption("So wenige Zyklen lassen keine Vorhersage zu.")


def cycle_compare():
    a, b = st.columns(2, vertical_alignment="bottom")
    pick = a.segmented_control("Gestartet am letzten", [*COMPARE, "Jahresbeginn"], default="Hoch", required=True)
    single = b.segmented_control("Darstellung", ["Spanne", "Einzelne Zyklen"], default="Spanne", required=True) == "Einzelne Zyklen"
    if pick == "Jahresbeginn":
        return cycle_ytd(single)
    kind, goal, goals, since = COMPARE[pick]
    lines = signals.compare(e.price, kind)
    if single:
        return cycle_single(pick, kind, goal, since, lines)
    st.write("Alle Zyklen starten hier am selben Punkt. Die graue Fläche zeigt, wo der Kurs in den letzten drei Zyklen lag, die weiße Linie ist jetzt.")
    past = [x for x in lines if not x[3]][-3:]
    _, start, now, _ = lines[-1]
    percent = kind == "Top"
    text = (lambda v: signed((v - 1) * 100)) if percent else (lambda v: fmt(v, 1 if v < 10 else 0) + "x")
    day, edge = now.index[-1], int(max(END, now.index[-1] + 60))
    window = pick_window("zoom_band_" + pick, near_today(day, edge, start), 0, edge, (max(day - 180, 0), min(day + 180, edge)))
    fig = band_chart({str(d.year): s for _, d, s, _ in past}, now, text)
    ends = [min((t - d).days for t in signals.turns(e.price, goal) if t > d) for _, d, _, _ in past]
    fig.add_vrect(x0=min(ends), x1=max(ends), fillcolor=BLUE, opacity=.14, line_width=0, layer="below")
    fig.add_annotation(x=max(ends), y=.99, yref="paper", xanchor="left", yanchor="top", xshift=4, text=f"Frühere {goals}", showarrow=False, font=dict(size=13, color=BLUE))
    multiple_axis(fig, percent)
    fig.update_xaxes(title=f"Tage seit {since}", range=window or [0, edge])
    fit_log(fig, [now, *(s for _, _, s, _ in past)], window or [0, edge])
    show(fig, 480, zoom=True)
    then = [s[s.index <= day].iloc[-1] for _, _, s, _ in past if s.index[-1] >= day - 7]
    if then and day:
        v, n = now.iloc[-1], sum(x > now.iloc[-1] for x in then)
        st.write(f"**Heute ist Tag {day}.** Der Kurs steht bei **{text(v)}**, in den letzten drei Zyklen waren es am selben Tag {text(min(then))} bis {text(max(then))}. " +
                 ("Er hält sich damit besser als in allen dreien." if n == 0 else "Er liegt damit unter allen dreien." if n == len(then) else "Das liegt innerhalb der früheren Spanne."))
    st.write(f"Die früheren {goals} kamen nach **{min(ends)} bis {max(ends)} Tagen** (blau markiert).")
    if not percent:
        st.caption("2x bedeutet verdoppelt, 0,5x halbiert.")
    if kind == "Bottom":
        st.caption(f"Gezählt wird ab dem letzten bestätigten Tief vom {start:%d.%m.%Y}.")
    st.caption("Drei Zyklen sind sehr wenig. Aus der Spanne lässt sich kein Datum und kein Kursziel ableiten.")


def cycle_seasons():
    this, month = e.index[-1].year, e.index[-1].month
    ys = signals.years(e.price)
    twin = [y for y in range(this - 12, this, 4) if y in ys]
    st.subheader(f"{this} im Vergleich")
    every = st.toggle("Mit allen Jahren ab 2013 vergleichen")
    chosen = [y for y in ys if 2013 <= y < this] if every else twin
    text, day = signed, int(ys[this].index[-1])
    window = pick_window("zoom_year", {"Ganzes Jahr": None, "Rund um heute": (max(day - 75, 1), min(day + 45, 366)), "Nah heran": (max(day - 25, 1), min(day + 20, 366))}, 1, 366, (max(day - 120, 1), min(day + 30, 366)), "Tag im Jahr")
    fig = band_chart({str(y): ys[y] for y in chosen}, ys[this], text, middle=every)
    fig.add_hline(y=0, line=dict(color=GREY, width=1))
    fig.update_yaxes(ticksuffix=" %")
    first = pd.date_range(f"{this}-01-01", periods=12, freq="MS")
    fig.update_xaxes(tickvals=[d.dayofyear for d in first], ticktext=MONTHS, range=[1, 366])
    if window:
        a, b = window
        gap = 7 if b - a <= 75 else 14 if b - a <= 150 else 30
        marks = list(range(int(a), int(b) + 1, gap))
        low, _, high = band({str(y): ys[y] for y in chosen}, *((.25, .75) if every else ()))
        part = pd.concat([x[(x.index >= a) & (x.index <= b)] for x in (low, high, ys[this])]).dropna()
        fig.update_xaxes(tickvals=marks, ticktext=[f"{first[0] + pd.Timedelta(days=m - 1):%d.%m.}" for m in marks], range=[a, b])
        if len(part):
            pad = max((part.max() - part.min()) * .06, 1)
            fig.update_yaxes(range=[part.min() - pad, part.max() + pad])
    show(fig, 420, zoom=True)
    st.caption("Graue Fläche: die mittlere Hälfte aller Jahre ab 2013." if every else
               f"Graue Fläche: {', '.join(map(str, twin[:-1]))} und {twin[-1]}. Diese Jahre standen an derselben Stelle im Vier-Jahres-Rhythmus wie {this}.")
    st.subheader("Gute und schlechte Monate")
    m = signals.months(e.price).loc[2013:]
    full = m.copy()
    full.loc[this, month] = np.nan  # laufender Monat zählt noch nicht
    now = full[month].dropna()
    st.write(f"**{LONG[month - 1]}** war seit 2013 in **{(now > 0).sum()} von {len(now)} Jahren** im Plus, der mittlere Wert liegt bei {text(now.median())}. " +
             (f"Bisher steht der Monat bei {text(m.loc[this, month])}." if pd.notna(m.loc[this, month]) else ""))
    m.loc["Mitte"] = full.median()
    fig = go.Figure(go.Heatmap(z=m.values, x=MONTHS, y=[str(y) for y in m.index], zmin=-40, zmax=40, xgap=2, ygap=2, showscale=False,
                               colorscale=[[0, "#b3383b"], [.5, "#1b2431"], [1, "#2f9e5f"]], hovertemplate="%{x} %{y}: %{z:.1f} %<extra></extra>",
                               text=[["" if pd.isna(v) else f"{round(v):+d}".replace("+0", "0") for v in row] for row in m.values], texttemplate="%{text}"))
    fig.update_yaxes(autorange="reversed", type="category")
    fig.update_layout(dragmode=False, hovermode="closest")
    show(fig, 540)
    st.caption("Veränderung je Monat in Prozent. „Mitte“ ist der Median der abgeschlossenen Monate, einzelne Jahre weichen stark davon ab.")


MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
LONG = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def cycle_page():
    st.title("Marktzyklus")
    st.markdown(f"**Aktuelle Phase: {answers.PHASES[ph[0]]}.** {ph[1]}")
    views = {"Überblick": cycle_overview, "Vergleich": cycle_compare, "Monate": cycle_seasons}
    views[st.segmented_control("Ansicht", list(views), default="Überblick", label_visibility="collapsed") or "Überblick"]()
    st.caption("Die Hochs und Tiefs wurden im Nachhinein festgelegt. Frühere Zyklen müssen sich nicht wiederholen. Keine Anlageberatung.")


COIN_COLOR = {"Bitcoin": "#d98319", "Ethereum": "#5a7ff0", "Solana": "#2bb59a", rotation.ALTS: "#a8508f"}
EXTRA_COLOR = ["#ffffff", "#e0c04b", "#8b96a8"]
DASH = ["solid", "dash", "dot"]


def coin_colors(names):
    free = iter(EXTRA_COLOR)
    return {n: COIN_COLOR.get(n) or next(free, "#8b96a8") for n in names}


def pick_coins(key, default):
    """Die vier wichtigsten als Tasten, dazu höchstens drei weitere aus der Liste."""
    P = C["prices"]
    main = [n for n in (*rotation.MAIN, rotation.ALTS) if P[n].notna().any()]
    a, b = st.columns([3, 2], vertical_alignment="bottom")
    chosen = a.pills("Coins", main, selection_mode="multi", default=[n for n in default if n in main], key=key) or []
    more = b.multiselect("Weitere", [n for n in rotation.MORE if P[n].notna().sum() > 120], max_selections=3, key=key + "_more", placeholder="Coin hinzufügen")
    return [n for n in main if n in chosen] + more


@st.cache_resource(show_spinner=False, max_entries=1)
def coin_file(stand, day, files, built):
    return ticker.coins(rotation.check(C["prices"], C["today"], C["facts"]))


def coin_warnings(t):
    """Höchstens drei Zeilen: was in der Tabelle leicht übersehen wird."""
    F, rel, out = C["facts"], t.set_index("Coin")["gegen Bitcoin"], []
    if all(pd.isna(x[k]) for x in F.values() for k in ("umlauf", "umsatz")):
        return ["Umsatz und Token-Mengen sind gerade nicht verfügbar. Neuer Versuch folgt automatisch."]
    names = lambda ok: ", ".join(n for n in F if n in rel.index and ok(F[n], rel[n]))
    for text, ok in (("**Kurs stärker als Bitcoin, aber Umsatz fällt deutlich:** {}. Die Stärke kommt also nicht aus dem Geschäft.", lambda x, q: q > 0 and x["trend"] < -20),
                     ("**Erst die Hälfte der Token oder weniger im Umlauf:** {}. Neue Token können den Kurs drücken.", lambda x, q: x["umlauf"] <= 50),
                     ("**Umsatz wächst, Kurs trotzdem schwächer als Bitcoin:** {}. Einen genaueren Blick wert, aber kein Kaufsignal.", lambda x, q: q < 0 and x["trend"] > 20)):
        if names(ok):
            out.append(text.format(names(ok)))
    return out


def coin_now():
    """Antwort auf: Wo stehen wir, und was hieß das früher für die Auswahl?"""
    P, parts, t = C["prices"], C["phases"], C["today"]
    name, start, _, _ = parts[-1]
    main = [*rotation.MAIN, rotation.ALTS]
    old = [(a, b) for n, a, b, live in parts if n == name and not live]
    runs = [{c: rotation.change(P[c], a, b) for c in main if pd.notna(rotation.change(P[c], a, b))} for a, b in old]
    runs = [x for x in runs if len(x) > 1]
    btc = sum(max(x, key=x.get) == "Bitcoin" for x in runs)
    beaten = t[(t.Coin != "Bitcoin") & (t["gegen Bitcoin"] > 0)].Coin.tolist()
    head = {"Bärenmarkt": "Im Bärenmarkt hielt sich Bitcoin meist am besten.", "Erholung": "In der Erholung lag Bitcoin selten weit hinten.", "Neue Höchststände": "Jetzt entscheidet sich, ob Altcoins aufholen."}[name] \
        if name != "Bärenmarkt" or btc * 2 >= len(runs) else "Im Bärenmarkt fiel fast alles gleich stark."
    st.html(f'<div style="font-size:18px;font-weight:600;line-height:1.35">{head}</div>')
    more, help_ = st.columns(2)
    more = more.expander("Warum? Phase und Auffälligkeiten")
    more.write(f"Bitcoin ist seit dem {start:%d.%m.%Y} in der Phase **{name}**. " +
             (f"In {btc} von {len(runs)} früheren Phasen dieser Art schnitt Bitcoin besser ab als Ethereum, Solana und der Altcoin-Korb. " if runs else "") +
             (f"Von den genauer verfolgten Coins schlugen Bitcoin in den letzten 90 Tagen: **{', '.join(beaten)}**." + (" Im Plus war trotzdem keiner." if (t["90 Tage"] < 0).all() else "") if beaten else "In den letzten 90 Tagen schlug **keiner** der genauer verfolgten Coins Bitcoin."))
    for line in coin_warnings(t):
        more.markdown(f"- {line}")
    with help_.expander("Was bedeuten die Spalten?"):
        st.write("Ein Klick auf den Stern legt einen Coin in deine **Watchlist**. Über „Spalten“ wählst du aus, was du sehen willst. Ein Klick auf eine Überschrift sortiert, ein Klick auf einen Coin öffnet seinen Chart.\n\n"
                 f"- **Auswahl:** die 100 größten Coins laut CoinMarketCap am {coinlist.STAND}, ohne Stablecoins, dazu dogwifhat. Die Zahlen kommen von CoinGecko, deshalb kann die Reihenfolge leicht abweichen.\n"
                 "- **Marktwert:** Preis mal Anzahl der Coins im Umlauf.\n"
                 "- **Volumen:** So viel wurde in 24 Stunden an allen erfassten Börsen gehandelt.\n"
                 "- **Gegen Bitcoin:** Vorsprung oder Rückstand in den letzten 90 Tagen, soweit Binance den Coin so lange handelt.\n"
                 "- **Unter Hoch:** Abstand zum bisherigen Höchstkurs. Bei zwölf Coins zählt der höchste Tagesschluss, bei den übrigen das Allzeithoch von CoinGecko.\n"
                 "- **Umsatz:** Einnahmen des Projekts in den letzten 90 Tagen, verglichen mit den 90 Tagen davor. Bei Bitcoin sind es die Gebühren im Netzwerk. Gibt es nur für einige Coins.\n"
                 "- **Im Umlauf:** Anteil der Coins, die es schon gibt. Ein kleiner Wert heißt, dass noch viele neue dazukommen können. Ohne feste Obergrenze, etwa bei Solana, zählt die heutige Gesamtmenge.\n\n"
                 "Ein Strich bedeutet: nicht vorhanden oder gerade nicht verfügbar. "
                 "Quellen: Preise von Coinbase, Binance und Hyperliquid, Marktdaten von [CoinGecko](https://www.coingecko.com), Umsatz von [DefiLlama](https://defillama.com), Bitcoin-Gebühren von [Kote Charts](https://kotecharts.com).")
    st.iframe(coin_file(*KEY, built("coins.html")), height=6000)


def coin_phases():
    P, parts, main = C["prices"], C["phases"], [*rotation.MAIN, rotation.ALTS]
    st.subheader("Welcher Coin lief in welcher Phase am besten?")
    st.html("""<style>.cp{display:grid;gap:6px;font-size:15px;font-variant-numeric:tabular-nums}.cp>div{padding:9px 12px;border-radius:8px;background:#151c27;text-align:right;align-content:center}.cp .h{background:none;color:#8b96a8;font-size:13px;padding:2px 12px}
.cp .l{text-align:left;background:none;padding-left:0}.cp .l small{display:block;color:#8b96a8;font-size:12px}.cp .win{outline:2px solid #6ea8fe;outline-offset:-2px;font-weight:600}
@media(max-width:700px){.cp{font-size:13px;gap:4px}.cp>div{padding:8px 6px}.cp .h{padding:2px 6px;font-size:12px}}</style>""")
    st.write("Jeder Bitcoin-Zyklus hat drei Abschnitte. Blau umrandet ist jeweils der beste Coin.")
    info = {"Bärenmarkt": "vom Hoch bis zum Tief", "Erholung": "vom Tief, bis Bitcoin sein altes Hoch wieder überschreitet", "Neue Höchststände": "vom Überschreiten des alten Hochs bis zum neuen Hoch"}
    for name in rotation.PHASES:
        rows, duel = "", {c: [] for c in main[1:]}
        for n, a, b, live in parts:
            v = {c: rotation.change(P[c], a, b) for c in main}
            if n != name or sum(pd.notna(x) for x in v.values()) < 2:
                continue
            best = max((c for c in main if pd.notna(v[c])), key=lambda c: v[c])
            for c in main[1:]:
                if not live and pd.notna(v[c]) and pd.notna(v["Bitcoin"]):
                    duel[c].append(v[c] > v["Bitcoin"])
            big = lambda x: f"{x / 100 + 1:,.0f}x".replace(",", ".") if x >= 900 else signed(x)
            rows += f'<div class="l">{a:%m/%Y} bis {"heute" if live else f"{b:%m/%Y}"}<small>{(b - a).days} Tage</small></div>' + "".join(
                f'<div class="{"win" if c == best else ""}">{big(v[c]) if pd.notna(v[c]) else "–"}</div>' for c in main)
        if rows:
            st.markdown(f"**{name}:** {info[name]}")
            some = [f"{c} in **{sum(x)} von {len(x)}**" for c, x in duel.items() if x]
            none_ = some and not any(sum(x) for x in duel.values())
            st.write("Kein anderer Coin schlug hier Bitcoin." if none_ else "Bitcoin geschlagen haben: " + ", ".join(some) + "." if some else "Noch kein abgeschlossener Vergleich.")
            st.html(f'<div class="cp" style="grid-template-columns:1.35fr repeat({len(main)},1fr)"><div class="h l"></div>' + "".join(f'<div class="h">{c}</div>' for c in main) + rows + "</div>")
    st.caption("Ethereum gibt es hier seit August 2015, den Altcoin-Korb seit Ende 2016, Solana seit August 2020. 10x bedeutet verzehnfacht. "
               "Hoch und Tief kennt man immer erst im Nachhinein. Nur das Überschreiten des alten Hochs siehst du sofort.")


def coin_chart():
    P, main = C["prices"], [*rotation.MAIN, rotation.ALTS]
    st.subheader("Zyklen vergleichen")
    mode = st.segmented_control("Art", ["Gleicher Zeitraum", "Zyklen übereinander"], default="Gleicher Zeitraum", required=True, label_visibility="collapsed", key="coin_mode")
    last = P.index[-1]
    if mode == "Gleicher Zeitraum":
        names = pick_coins("coin_same", main)
        low, top = C["low"], signals.turns(P["Bitcoin"], "Top")[-1]
        spans = {"Seit dem letzten Tief": (low, last), "Tief bis Hoch": (low, top), "Seit dem Hoch": (top, last), "Letzter Zyklus": (signals.turns(P["Bitcoin"], "Bottom")[-2], low), "1 Jahr": (last - pd.Timedelta(days=365), last)}
        spans = {k: v for k, v in spans.items() if (v[1] - v[0]).days >= 30}
        a, b = (pd.Timestamp(x) for x in pick_window("coin_span", spans, pd.Timestamp("2016-01-01").date(), last.date(), (low.date(), last.date()), "Kauf und Verkauf") or (low, last))
        cut = P[a:b]
        lines = {n: cut[n] / cut[n].iloc[0] for n in names if len(cut) and pd.notna(cut[n].iloc[0])}
        gone = [n for n in names if n not in lines]
        if not lines:
            return st.info("Wähle mindestens einen Coin, der am Starttag schon einen Kurs hatte.")
        colors, fig = coin_colors(names), go.Figure()
        for n, s in lines.items():
            fig.add_scatter(x=s.index, y=s * 1000, name=n, line=dict(color=colors[n], width=2.2), hovertemplate="%{y:,.0f} USD")
        fig.update_yaxes(type="log", tickformat=",.0f", ticksuffix=" $", nticks=8)
        fig.update_xaxes(tickformatstops=[dict(dtickrange=[None, "M1"], value="%d.%m.%y"), dict(dtickrange=["M1", "M11"], value="%m/%Y"), dict(dtickrange=["M12", None], value="%Y")])
        ends = sorted(((s.dropna().iloc[-1] * 1000, n) for n, s in lines.items()), reverse=True)
        st.write(f"Aus 1.000 USD vom {a:%d.%m.%Y} wurden bis zum {b:%d.%m.%Y}: " + ", ".join(f"**{n} {fmt(v, 0)} USD**" for v, n in ends) + ".")
        show(fig, 460, zoom=True)
        if gone:
            st.caption(f"Am Starttag noch ohne Kurs: {', '.join(gone)}.")
        return st.caption("Oben bedeutet gleicher Abstand gleiche Prozente. Ohne Gebühren und Steuern.")
    names = pick_coins("coin_over", ["Bitcoin", "Ethereum"])
    x, y = st.columns(2, vertical_alignment="bottom")
    pick = x.segmented_control("Alle starten am", ["Bitcoin-Tief", "Eigenen Tief", "Bitcoin-Hoch", "Halving"], default="Bitcoin-Tief", required=True, key="coin_start")
    btc = P["Bitcoin"]
    lows, tops = signals.turns(btc, "Bottom"), signals.turns(btc, "Top")
    starts = {"Bitcoin-Tief": lows, "Eigenen Tief": lows, "Bitcoin-Hoch": tops, "Halving": [pd.Timestamp(h) for h in signals.HALVINGS]}[pick][-3:]
    label = {f"{d:%m/%Y}" + (", jetzt" if d == starts[-1] else ""): d for d in starts}
    cycles = y.pills("Zyklen ab", list(label), selection_mode="multi", default=list(label)[-2:], key="coin_cycles_" + pick)
    colors, fig, drawn, table, day = coin_colors(names), go.Figure(), [], [], (last - starts[-1]).days
    window = pick_window("coin_zoom_" + pick, near_today(day, max(END, day)), 0, int(max(END, day)), (max(day - 180, 0), min(day + 180, int(max(END, day)))))
    for n in names:
        for c in cycles or []:
            d = label[c]
            s = P[n].dropna()
            if pick == "Eigenen Tief":  # tiefster Kurs rund um das Bitcoin-Tief
                near = s[d - pd.Timedelta(days=200):d + pd.Timedelta(days=200)]
                d = near.idxmin() if len(near) > 300 or (len(near) and s.index[0] < d - pd.Timedelta(days=200)) else d
            if d not in s.index:
                continue
            line = signals.since(s, d, int(max(END, day)))
            k = len(starts) - 1 - starts.index(label[c])
            drawn.append(line)
            fig.add_scatter(x=line.index, y=line, name=f"{n} {d:%m/%y}", line=dict(color=colors[n], width=2.6 if k == 0 else 1.7, dash=DASH[k]),
                            customdata=[f"{fmt(v, 2 if v < 10 else 0)}x" for v in line], hovertemplate="%{customdata}")
            best = line.idxmax()
            at = lambda t: f"{fmt(line[t], 2 if line[t] < 10 else 0)}x" if t in line.index else "–"
            table.append({"Coin": n, "Start": d.date(), "Nach 1 Jahr": at(365), "Nach 2 Jahren": at(730), f"Am Tag {day}": at(day), "Höchster Stand": f"{at(best)} am Tag {best}"})
    if not drawn:
        return st.info("Wähle mindestens einen Coin und einen Zyklus, in dem es ihn schon gab.")
    multiple_axis(fig, False)
    fig.update_xaxes(title="Tage seit dem Start")
    fig.add_vline(x=day, line=dict(color="#8b96a8", width=1, dash="dot"))
    if window:
        fig.update_xaxes(range=window)
        fit_log(fig, drawn, window)
    show(fig, 500, zoom=True)
    st.caption("Durchgezogen: der jüngste Zyklus. Gestrichelt und gepunktet: ältere. Die senkrechte Linie zeigt, wie weit der jüngste Zyklus heute ist. 2x bedeutet verdoppelt.")
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch", column_config={"Start": st.column_config.DateColumn(format="DD.MM.YYYY")})


def coin_ratio():
    P = C["prices"]
    st.subheader("Wann schlug ein Coin Bitcoin?")
    names = [n for n in P if n != "Bitcoin" and P[n].notna().sum() > 200]
    coin = st.selectbox("Coin", names, key="coin_ratio")
    q = (P[coin] / P["Bitcoin"]).dropna()
    q = q / q.iloc[0]
    good = [w for w in rotation.windows(q) if q[w[1]] / q[w[0]] >= 1.4]
    fig = go.Figure(go.Scatter(x=q.index, y=q, line=dict(color=COIN_COLOR.get(coin, "#ffffff"), width=2), customdata=[f"{fmt(v, 2)}x" for v in q], hovertemplate="%{customdata}<extra></extra>"))
    for a, b, _ in good:
        fig.add_vrect(x0=a, x1=b, fillcolor=COLD, opacity=.2, line_width=0, layer="below")
    multiple_axis(fig, False, wide=q.max() / q.min() > 15)
    fig.update_xaxes(tickformatstops=[dict(dtickrange=[None, "M1"], value="%d.%m.%y"), dict(dtickrange=["M1", "M11"], value="%m/%Y"), dict(dtickrange=["M12", None], value="%Y")])
    inside = sum((b - a).days for a, b, _ in good) / max((q.index[-1] - q.index[0]).days, 1) * 100
    end = q.iloc[-1]
    st.write(f"Steigt die Linie, läuft {coin} besser als Bitcoin. Das gelang deutlich in **{len(good)} Zeitfenstern**, zusammen {fmt(inside, 0)} % der Zeit (blau hinterlegt). "
             f"Wer seit {q.index[0]:%m/%Y} durchgehend {coin} statt Bitcoin hielt, hat heute **{fmt(end, 2 if end < 10 else 0)}x** so viel.")
    show(fig, 380, zoom=True)
    if good:
        st.dataframe(pd.DataFrame([{"Von": a.date(), "Bis": b.date(), "Tage": (b - a).days, "Vorsprung vor Bitcoin": signed((q[b] / q[a] - 1) * 100), f"{coin} in USD": signed(rotation.change(P[coin], a, b))} for a, b, _ in good[::-1]]),
                     hide_index=True, width="stretch", column_config={k: st.column_config.DateColumn(format="DD.MM.YYYY") for k in ("Von", "Bis")})
    st.caption("Ein Fenster zählt, wenn der Vorsprung auf mindestens 40 % wächst. Es endet am höchsten Punkt, bevor ein Viertel verloren geht. Anfang und Ende sieht man erst danach.")


def coin_test():
    st.subheader("Hat Umschichten geholfen?")
    st.write("Geprüft ist eine einfache Regel ohne Rückschau: jede Woche alles in den Coin, der in den letzten 90 Tagen am besten lief.")
    long, short = C["long"].set_index("Vorgehen"), C["short"].set_index("Vorgehen")
    head = f"Seit {C['low']:%m/%Y}"
    show_ = lambda v: "–" if pd.isna(v) else f"{fmt(v, 2 if v < 10 else 0)} USD"
    t = pd.DataFrame({"Vorgehen": long.index, "Seit 07/2017": [show_(v) for v in long["Aus 1 USD"]], head: [show_(short["Aus 1 USD"].get(n, np.nan)) for n in long.index],
                      "Größter Rückgang": [signed(v) for v in long["Größter Rückgang"]]})
    st.dataframe(t, hide_index=True, width="stretch", column_config={"Vorgehen": st.column_config.TextColumn(width="large")})
    if "Dasselbe mit Solana" in long.index:
        rule = "Immer der Stärkste: Bitcoin, Ethereum, Altcoins"
        a, b = long["Aus 1 USD"], short["Aus 1 USD"]
        lost = a[rule] < a["Nur Bitcoin"] and b.get(rule, 0) < b.get("Nur Bitcoin", 0)
        st.write(("**Ohne Solana brachte die Regel in beiden Zeiträumen weniger als Bitcoin einfach zu halten.** " if lost else "") +
                 "Der Unterschied mit Solana ist kein Beweis für die Regel: Dass gerade Solana so stark steigen würde, wusste damals niemand.")
    st.caption(f"Endstand aus 1 USD, {fmt(rotation.FEE * 100, 1)} % Kosten je Umschichtung, ohne Steuern. In Deutschland kann jeder Wechsel innerhalb eines Jahres steuerpflichtig sein.")


def coins_page():
    st.html(SLIM)
    st.title("Coins im Vergleich")
    if C["prices"][["Ethereum", rotation.ALTS]].notna().sum().min() < 400 or len(C["today"]) < 2:
        return st.info("Die Kurse von Ethereum und den Altcoins werden noch geladen. Schau in ein paar Minuten wieder vorbei.")
    view = st.segmented_control("Ansicht", ["Coin-Check", "Zyklen", "Gegen Bitcoin"], default="Coin-Check", required=True, label_visibility="collapsed", key="coin_view")
    if view == "Coin-Check":
        coin_now()
        return st.caption("Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")
    if view == "Zyklen":
        coin_chart()
        coin_phases()
    else:
        coin_ratio()
        coin_test()
    with st.expander("Was steckt im Altcoin-Korb?"):
        year = C["prices"].index[-1].year
        st.write(f"Anfang jedes Jahres zu gleichen Teilen die zehn größten Altcoins **von damals**, ohne Bitcoin, Ethereum, Solana und Stablecoins. Zurzeit: {', '.join(rotation.basket(year))}.")
        st.write("Verlierer bleiben drin, zum Beispiel LUNA, das 2022 wertlos wurde. Würde man nur die Coins nehmen, die heute groß sind, sähen Altcoins viel besser aus, als sie waren.")
    with st.expander("Wie verlässlich ist das?"):
        st.write("- **Nur zwei bis drei Zyklen.** Was 2017 und 2021 klappte, blieb im letzten Zyklus aus.\n"
                 "- **Solana und die weiteren Coins sind Überlebende.** Viele ähnliche Coins gibt es nicht mehr. Ihre Zahlen zeigen, was möglich war, nicht was zu erwarten ist.\n"
                 "- **Quellen:** Binance, Hyperliquid und Coin Metrics. Hyperliquid und Kaspa werden dort nicht im Spothandel von Binance geführt.")
    st.caption("Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")


def level_name(v, zones):
    return next(n for a, b, n in zones if a <= v < b)


def zone_dial(v, zones=feargreed.ZONES, left="0 Angst", right="Gier 100", label="Fear and Greed Index"):
    """Halbkreis aus fünf Zonen, der weiße Punkt steht genau beim heutigen Wert."""
    def at(x, r=120):
        w = np.pi * (1 - x / 100)
        return f"{150 + r * np.cos(w):.1f} {146 - r * np.sin(w):.1f}"
    arcs, name = "", level_name(v, zones)
    for i, (a, b, n) in enumerate(zones):
        a, b = a + (.9 if i else 0), min(b, 100) - (.9 if i < 4 else 0)
        arcs += (f'<path d="M {at(a)} A 120 120 0 0 1 {at(b)}" fill="none" stroke="{risk.color((a + b) / 2)}" stroke-width="{20 if n == name else 12}" '
                 f'opacity="{1 if n == name else .5}"/>')
    x, y = at(min(max(v, 0), 100)).split()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 160">{arcs}<circle cx="{x}" cy="{y}" r="11" fill="#fff" stroke="#0e131a" stroke-width="5"/></svg>')
    # Als Bild eingebettet, weil Streamlit Zeichnungen direkt in der Seite herausfiltert
    st.html(f'<div style="position:relative;max-width:380px;margin:0 auto"><img alt="{label} {v:.0f} von 100, {name}" style="display:block;width:100%" '
            f'src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'
            f'<div style="position:absolute;left:0;right:0;bottom:4%;text-align:center"><div style="font-size:72px;font-weight:600;line-height:1">{v:.0f}</div>'
            f'<div style="font-size:21px;font-weight:600;color:{risk.color(v)};margin-top:4px">{name}</div></div></div>'
            f'<div style="display:flex;justify-content:space-between;max-width:380px;margin:0 auto;padding:0 12px;box-sizing:border-box;font-size:13px;color:{GREY}"><span>{left}</span><span>{right}</span></div>')


def mood_chart():
    zone_chart("Bitcoin und die Stimmung", mood, feargreed.ZONES, "mood_span", {"30 Tage": 30, "1 Jahr": 365, "4 Jahre": 1461, "Alles": 99999})
    st.caption("Oben der Bitcoin-Kurs in USD, gefärbt nach der Stimmung des Tages. Unten der Index, gepunktet die Grenzen zu extremer Angst (bis 25) und extremer Gier (ab 76). "
               "Quelle des Index: [Alternative.me](https://alternative.me/crypto/fear-and-greed-index/)")


def zone_chart(title, series, zones, key, spans):
    """Oben Bitcoin, unten der Index, beide in derselben Farbe."""
    a, b = st.columns([3, 2], vertical_alignment="bottom")
    a.subheader(title)
    days = spans[b.segmented_control("Zeitraum", list(spans), default="Alles", required=True, label_visibility="collapsed", key=key)]
    still(lambda: zone_figure(series, zones, days), key, days)


def zone_figure(series, zones, days):
    m = series[series.index >= series.index[-1] - pd.Timedelta(days=days)].asfreq("D")
    price = e.price[m.index[0]:].dropna()
    v = m.reindex(price.index)
    fig = make_subplots(rows=2, shared_xaxes=True, row_heights=[.62, .38], vertical_spacing=.05)
    seen = v.dropna()
    tinted(fig, price[seen.index], seen, 5 if days <= 30 else 4 if days <= 365 else 3.2, "Bitcoin", "%{y:,.0f} USD", row=1, col=1)
    fig.add_scatter(x=m.index, y=m, name="Index", customdata=["" if pd.isna(x) else level_name(x, zones) for x in m], hovertemplate="%{y:.0f}, %{customdata}", showlegend=False,
                    line=dict(color="#e7ebf2" if days <= 365 else "rgba(231,235,242,.35)", width=2 if days <= 365 else .7), fill="tozeroy",
                    fillgradient=dict(type="vertical", start=0, stop=100, colorscale=[[x, c] for x, c in risk.SCALE]), row=2, col=1)
    fig.add_scatter(x=[m.index[-1]], y=[m.iloc[-1]], mode="markers", hoverinfo="skip", showlegend=False,
                    marker=dict(size=11, color=risk.color(m.iloc[-1]), line=dict(color="#fff", width=2)), row=2, col=1)
    for y in (zones[1][0], zones[4][0]):
        fig.add_hline(y=y, line=dict(color="#e7ebf2", width=1, dash="dot"), opacity=.55, row=2, col=1)
    if days > 365:
        fig.update_yaxes(type="log", tickvals=[10, 100, 1000, 5000, 10000, 20000, 40000, 80000, 160000], tickformat=",.0f", row=1, col=1)
    fig.update_yaxes(tickformat=",.0f", row=1, col=1)
    fig.update_yaxes(range=[0, 100], tickvals=[0, 25, 50, 75, 100], row=2, col=1)
    if days <= 365:
        fig.update_xaxes(tickformat="%d.%m." if days <= 30 else "%m/%Y", nticks=6)
    fig.update_layout(dragmode=False)
    show(fig, 600)


def zone_table(t, zones, head):
    """Je Zone: wie oft Bitcoin danach im Plus war und die mittlere Rendite."""
    base = t.loc["Beliebiger Tag"]
    rows = "".join(
        f'<div class="fg-n"><i style="background:{risk.color((a + min(b, 100)) / 2) if n != "Beliebiger Tag" else "#8b96a8"}"></i>{n}</div>'
        f'<div class="fg-b"><span style="width:{t.Plus[n]:.1f}%;background:{risk.color((a + min(b, 100)) / 2) if n != "Beliebiger Tag" else "#8b96a8"}"></span><u style="left:{base.Plus:.1f}%"></u></div>'
        f'<div class="fg-p">{fmt(t.Plus[n], 0)} %</div><div class="fg-r">{signed(t.Rendite[n])}</div><div class="fg-d">{t.Tage[n]}{"" if n == "Beliebiger Tag" else f" in {t.Phasen[n]} Phase" + ("n" if t.Phasen[n] != 1 else "")}</div>'
        for a, b, n in [*zones, (0, 101, "Beliebiger Tag")] if t.Tage[n])
    st.html("""<style>
.fg-g{display:grid;grid-template-columns:150px 1fr 60px 110px 150px;gap:13px 16px;align-items:center;font-size:15px;font-variant-numeric:tabular-nums;margin-top:10px}
.fg-g .h{font-size:13px;color:#8b96a8}.fg-n{display:flex;align-items:center;gap:9px}.fg-n i{width:10px;height:10px;border-radius:50%;flex:none}
.fg-p,.fg-r,.fg-g .q{text-align:right}.fg-p{font-weight:600}.fg-d{color:#8b96a8;text-align:right;font-size:14px}
.fg-b{position:relative;height:14px;border-radius:4px;background:#1b2431}.fg-b span{position:absolute;inset:0 auto 0 0;border-radius:4px}.fg-b u{position:absolute;top:-4px;height:22px;width:2px;margin-left:-1px;background:#fff}
@media(max-width:700px){.fg-g{grid-template-columns:1fr 52px 74px;gap:6px 10px}.fg-b{grid-column:1/4;grid-row:auto;margin-bottom:10px;order:0}.fg-d,.fg-g .w{display:none}.fg-g{grid-auto-flow:row dense}}
</style><div class="fg-g"><div class="h">""" + head + """</div><div class="h w">Wie oft Bitcoin danach im Plus war</div><div class="h q">Im Plus</div><div class="h q">Mittlere Rendite</div><div class="h q w">Tage</div>""" + rows + "</div>")


def mood_test():
    """Hat der Index geholfen? Jede Zone gegen einen beliebigen Tag."""
    st.subheader("Taugt der Index etwas?")
    span = st.segmented_control("Bitcoin danach, nach", list(feargreed.SPANS), default="1 Jahr", required=True, key="mood_after")
    still(lambda: mood_facts(span), span)


def mood_facts(span):
    t = feargreed.after(e.price, mood, feargreed.SPANS[span])
    base, low, high = t.loc["Beliebiger Tag"], t.loc["Extreme Angst"], t.loc["Extreme Gier"]
    if not (low.Tage and high.Tage):
        return st.info("Dafür reichen die Daten noch nicht.")

    def word(x):
        up, more = x.Plus - base.Plus, x.Rendite - base.Rendite
        return 1 if up > 5 and more > 0 else -1 if up < -5 and more < 0 else 0
    a, b = st.columns(2)
    for col, title, x, good in ((a, "Bei extremer Angst kaufen?", low, 1), (b, "Vor extremer Gier hüten?", high, -1)):
        w = word(x) * good
        text = {1: "Hat eher geholfen", 0: "Kein klarer Vorteil", -1: "Hat nicht geholfen"}[w]
        with col.container(border=True, height="stretch"):
            st.html(f'<div style="color:{GREY};font-size:14px">{title}</div><div style="font-size:24px;font-weight:600;line-height:1.4">{text}</div>'
                    f'<div style="font-size:15px;line-height:1.5">{span} später stand Bitcoin in <b>{fmt(x.Plus, 0)} %</b> der Fälle höher. An einem beliebigen Tag waren es <b>{fmt(base.Plus, 0)} %</b>.</div>')
    zone_table(t, feargreed.ZONES, "Stimmung am Tag")
    st.caption(f"Der weiße Strich markiert einen beliebigen Tag. Die mittlere Rendite ist der Median nach {span.replace('Monate', 'Monaten')}, "
               f"gerechnet mit allen Tagen seit {mood.index[0]:%m/%Y}, deren Ergebnis schon feststeht.")
    k = feargreed.turns(e.price, mood)
    tops, lows = k[k.Art == "Hoch"], k[k.Art == "Tief"]
    share = (mood < feargreed.ZONES[0][1]).mean() * 100
    if len(tops) and len(lows):
        st.markdown("**An den großen Wendepunkten**")
        hit = (lows.Zone == "Extreme Angst").sum()
        st.write(f"An **{hit} von {len(lows)} Tiefs** herrschte extreme Angst, an **{(tops.Zone == 'Extreme Gier').sum()} von {len(tops)} Hochs** extreme Gier. " +
                 (f"Extreme Angst gab es aber an **{fmt(share, 0)} % aller Tage**. Sie zeigt also nicht, wann das Tief erreicht ist." if hit else ""))
        st.dataframe(k, hide_index=True, width="stretch", column_config={"Tag": st.column_config.DateColumn(format="DD.MM.YYYY"), "Kurs (USD)": st.column_config.NumberColumn(format="localized")})
    x, y, n = feargreed.plan(e.price, mood)
    st.markdown("**Rechenbeispiel**")
    st.write(f"{n} Monate lang 100 USD im Monat. Wer immer sofort kaufte, machte aus 1 USD **{fmt(x)} USD**. Wer das Geld sammelte und erst bei extremer Angst kaufte, kam auf **{fmt(y)} USD**. "
             "Ohne Gebühren, Steuern und Zinsen.")


def mood_page():
    st.title("Fear & Greed Index")
    if mood.empty:
        return st.info("Der Index ist noch nicht geladen. Halvora versucht es beim nächsten Abruf erneut.")
    last, n = mood.index[-1], feargreed.streak(mood)
    st.write("Misst die Stimmung am Kryptomarkt von **0 (extreme Angst)** bis **100 (extreme Gier)**.")
    a, b = st.columns([1, 1], gap="medium")
    with a.container(border=True, height="stretch", vertical_alignment="center"):
        zone_dial(mood.iloc[-1])
        lower = (mood < mood.iloc[-1]).mean() * 100
        st.html(f'<div style="text-align:center;font-size:15px;line-height:1.5"><b>{feargreed.name(mood.iloc[-1])}{f" seit {n} Tagen in Folge" if n > 1 else " seit heute"}.</b><br>'
                f'{f"An {fmt(lower, 0)} % aller Tage seit 2018 war der Index tiefer." if lower >= .5 else "Tiefer war der Index seit 2018 fast nie."}</div>')
    with b.container(border=True, height="stretch", vertical_alignment="center"):
        st.html('<div style="display:flex;flex-direction:column">' + "".join(
            f'<div style="display:flex;align-items:center;gap:12px;padding:9px 2px;{"border-top:1px solid #1f2835" if i else ""}"><div style="flex:1;min-width:0"><div style="font-size:15px">{text}</div>'
            f'<div style="font-size:13px;color:{GREY}">{day:%d.%m.%Y}</div></div><div style="font-size:15px;color:{risk.color(v)};font-weight:600">{feargreed.name(v)}</div>'
            f'<div style="flex:none;width:40px;height:40px;border-radius:50%;border:3px solid {risk.color(v)};box-sizing:border-box;display:grid;place-items:center;font-size:15px;font-weight:600">{v:.0f}</div></div>'
            for i, (text, day, v) in enumerate(feargreed.past(mood))) + "</div>")
    old = (pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - last).days
    st.caption((f":orange[Stand {last:%d.%m.%Y}, nicht aktuell.]" if old > 1 else f"Stand {last:%d.%m.%Y}, ein neuer Wert pro Tag.") +
               " Quelle: [Alternative.me](https://alternative.me/crypto/fear-and-greed-index/). Blau heißt Angst, Rot heißt Gier.")
    mood_chart()
    mood_test()
    with st.expander("Wie entsteht der Index?"):
        st.write("Alternative.me rechnet ihn einmal am Tag aus:\n"
                 "- **25 % Kursschwankung,** verglichen mit den letzten 30 und 90 Tagen\n- **25 % Schwung und Handelsvolumen**\n- **15 % Social Media**\n"
                 "- **15 % Umfragen,** zurzeit ausgesetzt\n- **10 % Bitcoin-Anteil am Kryptomarkt**\n- **10 % Google-Suchen**")
        st.write("Etwa die Hälfte kommt also direkt aus dem Kurs. Deshalb folgt der Index dem Kurs eher, als dass er ihn ankündigt.")
        st.write("CoinMarketCap berechnet einen eigenen Index mit anderen Zutaten. Die Zahlen dort weichen deshalb etwas ab.")
    with st.expander("Wie verlässlich ist die Auswertung?"):
        st.write("- **Wenige unabhängige Fälle.** Viele Tage gehören zur selben Phase, entscheidend ist die Zahl der Phasen.\n"
                 "- **Nur Daten seit Februar 2018.** Das sind etwa zwei Marktzyklen.\n"
                 "- **Kein Blick in die Zukunft.** Der Wert erscheint um 0 Uhr UTC, gerechnet wird mit dem Schlusskurs desselben Tages.\n"
                 "- **„Geholfen“ heißt:** mehr als 5 Prozentpunkte Unterschied zu einem beliebigen Tag, und die mittlere Rendite passt dazu.")
    st.caption("Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")


# Nur auf der Chart-Seite: wenig Rand, und der Chart füllt genau die restliche Fensterhöhe
CHART_CSS = """<style>
[data-testid="stMainBlockContainer"]{padding:.7rem 1.2rem 0!important;max-width:none!important}
[data-testid="stHeader"]{background:transparent!important;pointer-events:none}
[data-testid="stHeader"] *{pointer-events:none!important}
[data-testid="stHeader"] :is(button,a),[data-testid="stHeader"] :is(button,a) *{pointer-events:auto!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"]{padding-left:6.4rem}
[data-testid="stMain"]{overflow:hidden!important}
[data-testid="stMain"] iframe{height:calc(100dvh - %dpx)!important;min-height:320px;display:block}
@media(max-width:767px){html:not([data-kurse="auf"]) .st-key-quotes{visibility:hidden}}
</style>"""


@st.cache_resource(show_spinner=False, max_entries=1)
def chart_file(stand, day, files, built, etp):
    return charts.html(e, R["score"], etp)


def chart_page():
    a, b = st.columns(2, vertical_alignment="center")
    view = a.segmented_control("Ansicht", ["Halvora-Chart", "TradingView"], default="Halvora-Chart", label_visibility="collapsed")
    if view == "TradingView":
        coin = b.selectbox("Coin", list(charts.TV), label_visibility="collapsed")
        st.iframe(charts.tradingview(coin), height=600)
    else:
        st.iframe(chart_file(*KEY, built("chart.html"), bool(boerse.key())), height=600)
    st.html(CHART_CSS % 70)


COLD, HOT = "#4c8dff", "#e5383b"  # günstig und überhitzt, wie beim Risk-Score
GREEN = "#35d08a"


def value(key, x):
    """Zahl mit Einheit in der passenden Genauigkeit."""
    c = extra.CATALOG[key]
    if pd.isna(x):
        return "keine Daten"
    text = fmt(x, 0) if key == "etf" else fmt(x, c["digits"]) if "digits" in c else auto(x)
    return ("+" if c["art"] == "fluss" and x > 0 else "") + text.replace("-", "−") + c.get("unit", "")


def fresh(key):
    """Letzter Wert, höchstens 45 Tage alt."""
    s = e[extra.column(key)].dropna()
    return s.iloc[-1] if len(s) and (e.index[-1] - s.index[-1]).days <= 45 else np.nan


def tone(p):
    return COLD if p < 10 else "#5cc8f5" if p < 30 else "#e7ebf2" if p <= 70 else "#f28a2e" if p <= 90 else HOT


def glance():
    """Alle Zyklus-Indikatoren untereinander, jeder mit einem Regler von günstig bis überhitzt."""
    now = {k: LAGE[k].dropna().iloc[-1] for k in extra.CYCLE if LAGE[k].notna().any() and not pd.isna(fresh(k))}
    if not now:
        return st.info("Noch keine Daten. Den Grund findest du unter „Datenprüfung“.")
    cold, hot = sum(p < 30 for p in now.values()), sum(p > 70 for p in now.values())
    st.markdown(f"**{cold} von {len(now)}** Indikatoren stehen im günstigen Bereich, **{hot}** im teuren.")
    rows = "".join(f'<div class="iv-n">{extra.CATALOG[k]["name"]}</div><div class="iv-v">{value(k, fresh(k))}</div>'
                   f'<div class="iv-b"><i style="left:{p:.0f}%"></i></div><div class="iv-w" style="color:{tone(p)}">{extra.word(p)}</div>' for k, p in now.items())
    st.html("""<style>
.iv-g{display:grid;grid-template-columns:minmax(150px,1.2fr) 90px 3fr 110px;gap:14px 16px;align-items:center;font-size:15px}
.iv-v{text-align:right;font-variant-numeric:tabular-nums;color:#a9b4c4}.iv-w{font-weight:600}
.iv-b{position:relative;height:8px;border-radius:4px;background:linear-gradient(90deg,#4c8dff,#2a4a7d 25%,#273142 45%,#273142 55%,#7a3336 78%,#e5383b)}
.iv-b i{position:absolute;top:-4px;width:4px;height:16px;margin-left:-2px;border-radius:2px;background:#fff;box-shadow:0 0 0 2px #0e131a}
@media(max-width:700px){.iv-g{grid-template-columns:1fr auto;gap:5px 12px}.iv-v{display:none}.iv-w{text-align:right;grid-row:auto}.iv-b{grid-column:1/3;order:0;margin-bottom:12px}
.iv-g{grid-auto-flow:row dense}}</style><div class="iv-g">""" + rows + "</div>")
    st.caption("Links heißt günstig, rechts überhitzt. Verglichen wird mit den letzten vier Jahren, weil alte feste Grenzwerte nicht mehr passen.")


def two_panels(s, name, log=False, unit=""):
    """Oben der Kurs, darunter der Indikator auf derselben Zeitachse."""
    price = e.price.reindex(s.index)
    fig = make_subplots(rows=2, shared_xaxes=True, row_heights=[.52, .48], vertical_spacing=.05)
    fig.add_scatter(x=price.index, y=price, name="Kurs", line=dict(color="#8b96a8", width=1.4), hovertemplate="%{y:,.0f} USD", showlegend=False)
    fig.update_yaxes(**log_axis(price.min(), price.max(), " $"), row=1, col=1)
    if log:
        fig.update_yaxes(**log_axis(s.min(), s.max(), unit), row=2, col=1)
    else:
        fig.update_yaxes(ticksuffix=unit, tickformat=",.0f" if s.abs().max() >= 1000 else None, nticks=6, row=2, col=1)
    fig.update_xaxes(range=[s.index[0], s.index[-1]])
    for y, text in ((1, "Kurs"), (.455, name)):
        fig.add_annotation(x=0, y=y, xref="paper", yref="paper", xanchor="left", yanchor="top", xshift=6, text=text, showarrow=False, font=dict(size=12, color="#c3ccd9"), bgcolor="rgba(14,19,26,.7)")
    fig.update_layout(dragmode=False)
    return fig, price


def log_axis(lo, hi, unit):
    """Logarithmische Achse mit wenigen runden Zahlen statt der kleinen Hilfsziffern."""
    powers = range(int(np.floor(np.log10(lo))), int(np.ceil(np.log10(hi))) + 1)
    for steps in ((1,), (1, 3), (1, 2, 5), (1, 1.5, 2, 3, 4, 5, 7), (1, 1.2, 1.4, 1.6, 1.8, 2, 2.5, 3, 3.5, 4, 4.5, 5, 6, 7, 8, 9)):
        ticks = [a * 10.0 ** p for p in powers for a in steps if lo * .98 <= a * 10.0 ** p <= hi * 1.02]
        if len(ticks) >= 4:
            break
    text = [f"{t:,.10f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,")) + unit for t in ticks]
    return dict(type="log", tickvals=ticks, ticktext=text)


def mark(fig, price, lage):
    """Günstige und überhitzte Tage im Kurs einfärben, bei allen Indikatoren gleich."""
    r = lage.reindex(price.index)
    for name, hit, color in (("Günstig", r < extra.LOW, COLD), ("Überhitzt", r > extra.HIGH, HOT)):
        fig.add_scatter(x=price.index, y=price.where(hit), mode="markers", name=name, marker=dict(size=5, color=color), hoverinfo="skip")


def cycle_chart(key, s):
    """Wandernde Zonen im unteren Teil, dieselben Tage sind oben im Kurs eingefärbt."""
    c = extra.CATALOG[key]
    low, high = (z.reindex(s.index) for z in extra.zones(e[extra.column(key)]))
    fig, price = two_panels(s, c["name"], c.get("log"), c.get("unit", ""))
    mark(fig, price, LAGE[key])
    top, bottom = max(s.max(), high.max()), min(s.min(), low.min())
    top, bottom = (top * 1.15, bottom / 1.15) if c.get("log") else (top + (top - bottom) * .06, bottom - (top - bottom) * .06)
    for edge, end, color in ((low, bottom, "rgba(76,141,255,.22)"), (high, top, "rgba(229,56,59,.20)")):
        fig.add_scatter(x=edge.index, y=edge, line=dict(width=0), hoverinfo="skip", showlegend=False, row=2, col=1)
        fig.add_scatter(x=edge.index, y=edge * 0 + end, fill="tonexty", fillcolor=color, line=dict(width=0), hoverinfo="skip", showlegend=False, row=2, col=1)
    fig.add_scatter(x=s.index, y=s, name=c["name"], line=dict(color="#ffffff", width=1.8), customdata=[value(key, v) for v in s], hovertemplate="%{customdata}", showlegend=False, row=2, col=1)
    if "line" in c:
        fig.add_hline(y=c["line"], line=dict(color="#a9b4c4", width=1, dash="dot"), row=2, col=1)
    fig.update_yaxes(range=[np.log10(bottom), np.log10(top)] if c.get("log") else [bottom, top], row=2, col=1)
    show(fig, 540)


def model_chart(key, s):
    fig = go.Figure()
    data = e.loc[s.index]
    for k, name, color in (("terminal", "Hoch-Modell", HOT), ("realized_price", "Einkaufspreis", "#e0b04b"), ("cvdd", "Tief-Modell", COLD)):
        y = data[k].dropna()
        if len(y):
            fig.add_scatter(x=y.index, y=y, name=name, line=dict(color=color, width=1.8), hovertemplate="%{y:,.0f} USD")
    fig.add_scatter(x=data.index, y=data.price, name="Kurs", line=dict(color="#ffffff", width=2.2), hovertemplate="%{y:,.0f} USD")
    fig.update_yaxes(**log_axis(data[["price", "cvdd"]].min().min(), data[["price", "terminal"]].max().max(), " $"))
    fig.update_xaxes(range=[data.index[0], data.index[-1]])
    fig.update_layout(dragmode=False)
    show(fig, 500)


def gap_text(gap, name):
    return f"Der Kurs liegt {fmt(abs(gap), 0)} % {'unter' if gap < 0 else 'über'} dem {name}."


def line_chart(key, s):
    """Oben Kurs und Preislinie, unten der Abstand in Prozent. Blau: Der Kurs lag unter der Linie."""
    c = extra.CATALOG[key]
    price = e.price.reindex(s.index)
    gap = (price / s - 1) * 100
    fig, _ = two_panels(gap, "Abstand des Kurses zur Linie", unit=" %")
    fig.data = []
    fig.add_scatter(x=price.index, y=price, name="Kurs", line=dict(color="#ffffff", width=1.8), hovertemplate="%{y:,.0f} USD", row=1, col=1)
    fig.add_scatter(x=s.index, y=s, name=c["name"], line=dict(color="#e0b04b", width=2), hovertemplate="%{y:,.0f} USD", row=1, col=1)
    fig.update_yaxes(**log_axis(min(price.min(), s.min()), max(price.max(), s.max()), " $"), row=1, col=1)
    for part, color, fill in ((gap.clip(lower=0), "#8b96a8", "rgba(139,150,168,.25)"), (gap.clip(upper=0), COLD, "rgba(76,141,255,.5)")):
        fig.add_scatter(x=part.index, y=part, fill="tozeroy", fillcolor=fill, line=dict(color=color, width=1), hoverinfo="skip", showlegend=False, row=2, col=1)
    fig.add_scatter(x=gap.index, y=gap, name="Abstand", mode="lines", line=dict(width=0), customdata=[signed(v) for v in gap], hovertemplate="%{customdata}", showlegend=False, row=2, col=1)
    show(fig, 540)


def one_chart(key, s):
    """Balken über und unter 1, seltene extreme Tage werden abgeschnitten."""
    c = extra.CATALOG[key]
    x = s - 1
    edge = max(abs(x.quantile(.002)) * 1.5, abs(x.quantile(.998)) * 1.5, .13)  # beide Grenzen bleiben immer sichtbar
    fig, price = two_panels(x.clip(-edge, edge), c["name"])
    low, high = s < extra.SOPR_LOW, s > extra.SOPR_HIGH
    for name, hit, color in (("Unter 0,9: Panikverkäufe", low, COLD), ("Über 1,1: hohe Gewinnmitnahmen", high, GREEN)):
        fig.add_scatter(x=price.index, y=price.where(hit.reindex(price.index, fill_value=False)), mode="markers", name=name, marker=dict(size=7, color=color), hoverinfo="skip")
        fig.add_hline(y=(extra.SOPR_LOW if color == COLD else extra.SOPR_HIGH) - 1, line=dict(color=color, width=1, dash="dot"), row=2, col=1)
    columns(fig, x.clip(-edge, edge), [COLD if v < extra.SOPR_LOW else GREEN if v > extra.SOPR_HIGH else "#4b7f6d" if v >= 1 else "#8f565c" for v in s], c["name"], [fmt(v, 3) for v in s])
    fig.add_hline(y=0, line=dict(color="#a9b4c4", width=1), row=2, col=1)
    step = next(k for k in (.01, .02, .05, .1, .2, .5, 1, 5, 20) if edge / k <= 4)
    ticks = [k * step for k in range(-int(edge / step), int(edge / step) + 1)]
    fig.update_yaxes(tickvals=ticks, ticktext=[fmt(1 + t, 2) for t in ticks], row=2, col=1)
    fig.update_layout(bargap=0)
    show(fig, 540)
    if (x.abs() > edge).any():
        st.caption(f"{int((x.abs() > edge).sum())} extreme Tage sind im Bild abgeschnitten, damit der Rest lesbar bleibt.")


def flow_chart(key, s):
    c = extra.CATALOG[key]
    fig, _ = two_panels(s, c["name"], unit=c["unit"] if key != "etf" else "")
    columns(fig, s, ["#3fb68b" if v >= 0 else "#e2646a" for v in s], c["name"], [value(key, v) for v in s])
    fig.add_hline(y=0, line=dict(color="#a9b4c4", width=1), row=2, col=1)
    fig.update_layout(bargap=0)
    show(fig, 520)


def volume_chart(key, s):
    """Balken für das Volumen, Kapitulationen blau. Dieselben Tage sind oben im Kurs markiert."""
    c, hit = extra.CATALOG[key], e.capitulation.reindex(s.index)
    fig, price = two_panels(s, c["name"], unit="x")
    fig.add_scatter(x=price.index, y=price.where(hit), mode="markers", name="Kapitulation", marker=dict(size=6, color=COLD), hoverinfo="skip")
    columns(fig, s, [COLD if h else "#e0b04b" if v >= extra.SPIKE else "#5b677a" for v, h in zip(s, hit)], c["name"], [value(key, v) for v in s])
    fig.add_hline(y=extra.SPIKE, line=dict(color="#a9b4c4", width=1, dash="dot"), row=2, col=1)
    fig.update_yaxes(rangemode="tozero", row=2, col=1)
    fig.update_layout(bargap=0)
    show(fig, 540)
    st.caption("Blau: Kapitulation, also mindestens 2x Volumen und mindestens 10 % Kursverlust in einer Woche. Gelb: mindestens 2x Volumen ohne solchen Kurssturz.")


def capitulations():
    """Alle bisherigen Kapitulationen ab 2014 und was danach geschah."""
    rows = []
    for a, b in risk.phases(e.capitulation["2014":], 30):
        start, year = e.price[a], e.price[a:a + pd.Timedelta(days=365)]
        full = a + pd.Timedelta(days=365) <= e.index[-1]
        rows.append({"Beginn": a.date(), "Ende": b.date(), "Kurs (USD)": round(start), "Volumen": round(e.spot[a:b].max(), 1),
                     "Danach noch tiefer (%)": round((year.min() / start - 1) * 100), "Nach 1 Jahr (%)": round((year.iloc[-1] / start - 1) * 100) if full else None})
    if not rows:
        return
    t = pd.DataFrame(rows)
    done, lows = t["Nach 1 Jahr (%)"].dropna(), [d for d in signals.turns(e.price, "Bottom") if d >= pd.Timestamp("2014")]
    near = sum(any(pd.Timestamp(r.Beginn) - pd.Timedelta(days=30) <= d <= pd.Timestamp(r.Ende) + pd.Timedelta(days=30) for r in t.itertuples()) for d in lows)
    deep = (t["Danach noch tiefer (%)"] <= -20).sum()
    st.markdown("**Taugt das als Signal für ein Tief?**")
    st.write(f"Nur zum Teil. Rund um **{near} von {len(lows)} großen Tiefs** gab es eine Kapitulation. Insgesamt waren es seit 2014 aber **{len(t)}**, und bei **{deep}** davon fiel der Kurs danach noch um mindestens 20 %. "
             f"Ein Jahr später stand er in {(done > 0).sum()} von {len(done)} abgeschlossenen Fällen höher.")
    view = pd.DataFrame({"Beginn": t.Beginn, "Ende": t.Ende, "Kurs (USD)": t["Kurs (USD)"], "Volumen": [f"{fmt(v, 1)}x" for v in t.Volumen],
                         "Danach noch tiefer": [("bisher " if pd.isna(y) else "") + ("nein" if v >= 0 else signed(v)) for v, y in zip(t["Danach noch tiefer (%)"], t["Nach 1 Jahr (%)"])],
                         "Nach 1 Jahr": ["noch offen" if pd.isna(v) else signed(v) for v in t["Nach 1 Jahr (%)"]]})
    st.dataframe(view[::-1], hide_index=True, width="stretch", column_config={**{k: st.column_config.DateColumn(format="DD.MM.YYYY") for k in ("Beginn", "Ende")},
                 "Kurs (USD)": st.column_config.NumberColumn(format="localized"), "Volumen": st.column_config.TextColumn(help="Höchster Wert in dieser Phase"),
                 "Danach noch tiefer": st.column_config.TextColumn(help="Tiefster Schlusskurs im folgenden Jahr, verglichen mit dem Kurs am ersten Tag")})
    st.caption("„Rund um“ heißt höchstens 30 Tage davor oder danach. Jede Kapitulation war sofort erkennbar, das Tief selbst erst im Nachhinein. Im Risk-Score wird das Volumen geprüft, zählt aber erst mit, wenn es Hochs und Tiefs zuverlässig genug anzeigt.")


def world_chart(key, s):
    c = extra.CATALOG[key]
    fig, _ = two_panels(s, c["name"], c.get("log"), c.get("unit", "") if key != "hash_30" else "")
    fig.add_scatter(x=s.index, y=s, name=c["name"], line=dict(color=BLUE, width=1.8), customdata=[value(key, v) for v in s], hovertemplate="%{customdata}", showlegend=False, row=2, col=1)
    show(fig, 520)


def verdict(key, s):
    """Zwei Sätze: Wo steht der Wert, und was bedeutet das?"""
    c = extra.CATALOG[key]
    x = s.iloc[-1]
    if c["art"] == "zyklus":
        p = LAGE[key].dropna()
        if p.empty:
            return "", "", "#e7ebf2"
        p = p.iloc[-1]
        text = "So niedrig wie fast nie in den letzten vier Jahren." if p < 1 else "So hoch wie fast nie in den letzten vier Jahren." if p > 99 else \
            f"Niedriger als an {fmt(100 - p, 0)} % der Tage in den letzten vier Jahren." if p < 50 else f"Höher als an {fmt(p, 0)} % der Tage in den letzten vier Jahren."
        return extra.word(p), text, tone(p)
    if c["art"] == "linie":
        gap = (e.price.reindex(s.index) / s - 1) * 100
        below = (gap["2012":] < 0).mean() * 100
        often = f"Seit 2012 lag er an {fmt(below, 0) if below >= 1 or below == 0 else 'weniger als 1'} % der Tage darunter."
        return "Kurs darunter" if gap.iloc[-1] < 0 else "Kurs darüber", f"{gap_text(gap.iloc[-1], c['name'])} {often}", COLD if gap.iloc[-1] < 0 else "#e7ebf2"
    if c["art"] == "um1":
        week, full = s.tail(7).mean(), e[extra.column(key)].dropna()
        blue, green = full.index[full < extra.SOPR_LOW], full.index[full > extra.SOPR_HIGH]
        if x < extra.SOPR_LOW or x > extra.SOPR_HIGH:
            return ("Blaues Signal", f"SOPR {fmt(x, 3)}, unter 0,9: Viele verkaufen gerade mit hohem Verlust.", COLD) if x < 1 else ("Grünes Signal", f"SOPR {fmt(x, 3)}, über 1,1: Viele nehmen gerade hohe Gewinne mit.", GREEN)
        last = " ".join(f"Letztes {n} Signal: {d[-1]:%d.%m.%Y}." for n, d in (("blaues", blue), ("grünes", green)) if len(d))
        return "Verkauf mit Verlust" if x < 1 else "Verkauf mit Gewinn", f"Kein Signal. SOPR {fmt(x, 3)}, in den letzten sieben Tagen im Schnitt {fmt(week, 3)}. {last}", "#e7ebf2"
    if c["art"] == "modelle":
        gap = (e.price.iloc[-1] / e.realized_price.dropna().iloc[-1] - 1) * 100
        return "Unter dem Einkaufspreis" if gap < 0 else "Über dem Einkaufspreis", f"Der Kurs liegt {fmt(abs(gap), 0)} % {'unter' if gap < 0 else 'über'} dem durchschnittlichen Einkaufspreis von {fmt(e.realized_price.dropna().iloc[-1], 0)} USD.", COLD if gap < 0 else "#e7ebf2"
    if c["art"] == "volumen":
        hits = e.index[e.capitulation]
        when = "" if not len(hits) else " Die Kapitulation läuft gerade." if e.capitulation.iloc[-1] else f" Die letzte Kapitulation war am {hits[-1]:%d.%m.%Y}."
        text = f"In den letzten sieben Tagen wurden {value(key, x)} so viele Bitcoin gehandelt wie im Jahr davor üblich.{when}"
        return ("Kapitulation", text, COLD) if e.capitulation.iloc[-1] else ("Sehr hoch", text, "#e0b04b") if x >= extra.SPIKE else ("Erhöht" if x >= 1.3 else "Ruhig" if x < .7 else "Normal", text, "#e7ebf2")
    if c["art"] == "fluss":
        return ("Zufluss", "Zurzeit kommt mehr Geld herein, als abgezogen wird.", "#3fb68b") if x >= 0 else ("Abfluss", "Zurzeit wird mehr Geld abgezogen, als hereinkommt.", "#e2646a")
    old = s[s.index <= s.index[-1] - pd.Timedelta(days=90)]
    if old.empty:
        return "", "", "#e7ebf2"
    d = x - old.iloc[-1] if c.get("unit") == " %" else (x / old.iloc[-1] - 1) * 100
    if abs(d) < (.1 if c.get("unit") == " %" else 1):
        return "Kaum verändert", "In den letzten 90 Tagen hat sich wenig getan.", "#e7ebf2"
    if "good" not in c:
        return "Steigt" if d > 0 else "Fällt", f"In 90 Tagen {'gestiegen' if d > 0 else 'gefallen'} um {fmt(abs(d), 0)} %.", "#e7ebf2"
    good = d * c["good"] > 0
    step = f"{fmt(abs(d), 2)} Prozentpunkte" if c.get("unit") == " %" else f"{fmt(abs(d), 0)} %"
    return "Rückenwind" if good else "Gegenwind", f"In 90 Tagen {'gestiegen' if d > 0 else 'gefallen'} um {step}.", "#3fb68b" if good else "#e2646a"


CHARTS = {"zyklus": cycle_chart, "linie": line_chart, "um1": one_chart, "modelle": model_chart, "fluss": flow_chart, "volumen": volume_chart, "umfeld": world_chart}


def indicator_page():
    st.title("Indikatoren")
    glance()
    st.subheader("Im Detail")
    st.html('<style>@media(max-width:700px){.st-key-area button{padding:0 9px!important}.st-key-area button p{font-size:13px!important}}</style>')
    group = st.segmented_control("Bereich", list(extra.GROUPS), default=extra.PRICE, required=True, label_visibility="collapsed", key="area")
    st.caption(extra.GROUPS[group])
    keys = [k for k, v in extra.CATALOG.items() if v["group"] == group]
    key = st.pills("Indikator", keys, format_func=lambda k: extra.CATALOG[k]["name"], default=keys[0], required=True, key="pick_" + group, label_visibility="collapsed")
    c = extra.CATALOG[key]
    s = e.price.dropna() if key == "modelle" else e[extra.column(key)].replace([np.inf, -np.inf], np.nan).dropna()
    s = s[s > 0] if c.get("log") else s
    st.markdown(f"#### {c['name']}")
    st.write(c["what"])
    if len(s) < 2 or (key == "modelle" and e.realized_price.dropna().empty):
        st.info("Noch keine Daten. Den Grund findest du unter „Datenprüfung“.")
    else:
        state, text, color = verdict(key, s)
        big = f"{fmt(e.price.iloc[-1], 0)} $" if key == "modelle" else f"{fmt(s.iloc[-1], 0)} $" if c["art"] == "linie" else value(key, s.iloc[-1])
        st.html(f'<div style="display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px"><span style="font-size:38px;font-weight:600;line-height:1.2">{big}</span>'
                f'<span style="font-size:20px;font-weight:600;color:{color}">{state}</span></div><div style="color:#a9b4c4">{text}</div>')
        if (e.index[-1] - s.index[-1]).days > 45:
            st.caption(f":orange[Letzter Wert vom {s.index[-1]:%d.%m.%Y}, nicht aktuell.]")
        long = (s.index[-1] - s.index[0]).days > 3650
        part = period(s, "t_" + key, (1, 4, 10) if long else (1,) if (s.index[-1] - s.index[0]).days < 1461 else (1, 4), "10 Jahre" if long else "Alles")
        still(lambda: CHARTS[c["art"]](key, part), key, len(part))
    st.markdown(f"**So liest du ihn:** {c['read']}")
    if key == "spot" and len(s) > 1:
        capitulations()
    rate = risk.test_rate(LAGE[key]) if key in extra.CYCLE else np.nan
    st.markdown(f"**Grenzen:** {c['limit']}" + ("" if pd.isna(rate) else f" Trefferquote bei Hochs und Tiefs seit 2019: **{fmt(rate)}** (0,5 wäre Raten, 1 perfekt)."))
    st.caption(f"Quelle: {c['source']}." + (" Farbige Bereiche: die niedrigsten und höchsten 10 % der letzten vier Jahre, jeweils mit dem Wissen von damals." if c["art"] == "zyklus" else
                                              " Farbige Punkte im Kurs: Tage mit einem SOPR unter 0,9 (blau) oder über 1,1 (grün)." if c["art"] == "um1" else ""))
    with st.expander("Welche Indikatoren fehlen und warum?"):
        st.write("Halvora zeigt nur Indikatoren, die etwas Eigenes aussagen und auf verlässlichen Daten beruhen. Diese wurden aussortiert:")
        for name, why in extra.REMOVED:
            st.markdown(f"- **{name}:** {why}")
        st.caption("MVRV, Hash Ribbons und aktive Adressen prüft der Risk-Score weiter. Ihr Gewicht sinkt dort von selbst, wenn sie schlechter werden. "
                   "Trefferquoten: Test von März 2019 bis Dezember 2026, 0,5 = Raten.")


def risk_chart(score, key, name, zones):
    """Oben der Kurs in der Farbe des Risikos, unten der Verlauf des Scores."""
    price = period(e.price[score.first_valid_index():].dropna(), key, (1, 4, 10))
    still(lambda: risk_figure(price, score, name, zones), key, len(price))


def risk_figure(price, score, name, zones):
    r = score.reindex(price.index)
    fig = make_subplots(rows=2, shared_xaxes=True, row_heights=[.68, .32], vertical_spacing=.04)
    tinted(fig, price, r, 3.2, "Kurs", "%{y:,.0f} USD, " + name + " %{customdata}", r.round(0), row=1, col=1)
    fig.add_scatter(x=r.index, y=r, name=name, line=dict(color="#e7ebf2", width=1.4), hovertemplate="%{y:.0f}", showlegend=False, row=2, col=1)
    for a, b, _ in zones:
        fig.add_hrect(y0=a, y1=min(b, 100), fillcolor=risk.color((a + min(b, 100)) / 2), opacity=.16, line_width=0, row=2, col=1)
    fig.update_yaxes(type="log", row=1, col=1)
    fig.update_yaxes(range=[0, 100], tickvals=[20, 40, 60, 80], row=2, col=1)
    show(fig, 620)


def bottom_signs():
    """Zeichen, die bei früheren Tiefs dazukamen. Sie ergänzen den Score, ohne ihn zu verändern."""
    known = lambda hit, there: hit.astype(float).where(there)  # Tage ohne Daten zählen nicht
    under = lambda line, factor=1.0: known(e.price <= e[line] * factor, e[line].notna() & e.price.notna())
    gap = lambda line: signed((e.price.iloc[-1] / e[line].dropna().iloc[-1] - 1) * 100) if e[line].notna().any() else ""
    panic = e.sopr.rolling(7, min_periods=5).min()
    m = mood.asfreq("D") if len(mood) else mood
    signs = {"Kurs unter dem Realized Price": (under("realized_price"), f"{gap('realized_price')} zur Linie"),
             "Kurs unter dem LTH Realized Price": (under("lth_price"), f"{gap('lth_price')} zur Linie"),
             "Kurs höchstens 10 % über dem Balanced Price": (under("balanced_price", 1.1), f"{gap('balanced_price')} zur Linie"),
             "SOPR unter 0,9 (7 Tage)": (known(panic < extra.SOPR_LOW, panic.notna()), f"tiefster Wert {fmt(panic.dropna().iloc[-1], 2)}" if panic.notna().any() else ""),
             "Extreme Angst (Fear & Greed bis 25)": (known(m < feargreed.ZONES[0][1], m.notna()), f"Index {fear:.0f}" if len(m) else ""),
             "Kapitulation mit hohem Spot-Volumen (30 Tage)": (known(e.capitulation.astype(float).rolling(30).max() == 1, e.spot.notna()),
                                                               f"zuletzt {e.index[e.capitulation][-1]:%d.%m.%Y}" if e.capitulation.any() else "")}
    t = risk.checklist(e.price, signs)
    if t.empty:
        return
    st.subheader("Tief-Checkliste")
    st.write(f"Diese Zeichen kamen rund um frühere Tiefs dazu. **Heute treffen {t.ja.sum()} von {len(t)} zu.** Die Liste verändert den Risk-Score nicht, sondern ergänzt ihn.")
    rows = "".join(f'<div class="bc-i" style="{f"background:{COLD};color:#0e131a" if x.ja else "border:2px solid #46536a"}">{"✓" if x.ja else ""}</div><div class="bc-n">{x.Zeichen}<span>{"trifft zu" if x.ja else "trifft nicht zu"}{", " + x.Heute if x.Heute else ""}</span></div>'
                   f'<div class="bc-t"><b>{x.Tiefs} von {x.von}</b><span>Tiefs</span></div><div class="bc-t"><b>{fmt(x.sonst, 0)} %</b><span>sonst</span></div>' for x in t.itertuples())
    st.html("""<style>.bc{display:grid;grid-template-columns:26px 1fr 84px 70px;gap:14px 14px;align-items:center;font-size:15px}
.bc-i{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:14px;box-sizing:border-box}
.bc span{display:block;font-size:13px;color:#8b96a8}.bc-t{text-align:right;font-variant-numeric:tabular-nums}.bc-t b{font-weight:600}
@media(max-width:700px){.bc{grid-template-columns:26px 1fr 62px 48px;gap:14px 10px}}</style><div class="bc">""" + rows + "</div>")
    st.caption("„Tiefs“: bei wie vielen großen Tiefs das Zeichen auftrat, höchstens 30 Tage davor oder danach. „Sonst“: wie oft es so nah an einem beliebigen Tag vorkommt. "
               "Je größer der Abstand zwischen beiden, desto mehr sagt es aus. Der LTH Realized Price ist zurzeit durch Umbuchungen der Börsen verzerrt. So wenige Tiefs beweisen nichts.")


def risk_page():
    st.title("Risk-Score")
    st.write("Fasst die verlässlichen On-Chain-Metriken zu einer Zahl zusammen. **Niedrig** heißt: ähnlich wie frühere gute Kaufphasen. "
             "**Hoch** heißt: ähnlich wie frühere Phasen vor großen Rückgängen.")
    with st.container(border=True):
        gauge(score)
        month = score - R["score"].iloc[-31]
        st.write(f"Vor 30 Tagen: {score - month:.0f}. " + ("Das Risiko steigt." if month > 3 else "Das Risiko sinkt." if month < -3 else "Kaum verändert."))
    st.subheader("Kurs, gefärbt nach Risiko")
    risk_chart(R["score"], "risk", "Risk-Score", risk.ZONES)
    still(risk_facts)
    with st.expander("Alle Metriken und ihre Trefferquoten"):
        st.write(f"Der Score lernt nach jedem abgeschlossenen Hoch und Tief dazu, zuletzt am {R['learned']:%d.%m.%Y}. Wird eine Metrik schlechter, sinkt ihr Gewicht. "
                 "Trefferquote 0,5 ist Raten, 1,0 wäre perfekt. Unter 0,6 zählt eine Metrik nicht mit.")
        st.write("Der Realized Price steckt schon im MVRV und zählt deshalb nicht doppelt. Nicht dabei sind Werte zu Lang- und Kurzzeithaltern (auch der LTH Realized Price), Börsenbeständen und Whales. Börsen buchen seit Herbst 2026 sehr viele Coins intern um und verfälschen sie.")
        st.dataframe(R["table"].round(2), hide_index=True, width="stretch")
    with st.expander("Wie verlässlich ist das?"):
        a, b = st.columns(2)
        card(a, "Trefferquote bei Tiefs, Test", fmt(R["low"]), "Nur ein abgeschlossenes Tief im Test (2022)")
        card(b, "Trefferquote bei Hochs, Test", fmt(R["high"]), "Verkaufszonen beginnen oft Monate vor dem Hoch")
        st.page_link(PAGES["sparplan"], label="Im Sparplan-Rechner mit eigenen Schwellen testen", icon=":material/savings:")
        st.write("Der Score zeigt Phasen, keine genauen Tage. Es gab bisher nur wenige Zyklen, und künftige können anders verlaufen. "
                 "Keine Anlageberatung.")


PLAN_START = {"dca_asset": "Bitcoin", "dca_rate": 100, "dca_rhythm": "Monatlich", "dca_span": "Seit 2019", "dca_plan": sparplan.BOTH, "dca_buy": 20, "dca_sell": 80, "dca_zone": (20, 80),
              "dca_signal": "Bitcoin-Risk", "dca_part": 10, "dca_money": "€", "dca_view": "Wert"}
PLAN_FIX, PLAN_OWN = "#d98319", "#6ea8fe"
# Seiten, die auf einen Bildschirm passen sollen: wenig Rand oben, nicht breiter als gut lesbar
HEAD_CSS = """<style>@media(min-width:901px){[data-testid="stHeader"]{background:transparent!important;pointer-events:none}[data-testid="stHeader"] button,[data-testid="stHeader"] a{pointer-events:auto}}</style>"""
SLIM = HEAD_CSS + """<style>[data-testid="stMainBlockContainer"]{padding-top:var(--top,3.6rem)!important;padding-bottom:2rem!important;max-width:1240px}[data-testid="stMainBlockContainer"] h1{font-size:32px!important;padding:0 0 5px!important}
@media(max-width:900px){[data-testid="stMainBlockContainer"]{padding-top:4rem!important}}
@media(max-width:767px){[data-testid="stMainBlockContainer"] h1{font-size:28px!important}}</style>"""
PLAN_CSS = """<style>.st-key-dca_in [data-testid="stHorizontalBlock"]{display:grid;gap:14px 16px}.st-key-dca_in [data-testid="stColumn"]{width:auto!important;min-width:0!important}
.st-key-dca_a [data-testid="stHorizontalBlock"]{grid-template-columns:1.25fr 1fr 1fr 1.25fr}.st-key-dca_b [data-testid="stHorizontalBlock"]{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}
.st-key-dca_chart{height:clamp(240px,calc(100vh - 533px - var(--top,3.6rem)),560px)!important;flex:none!important;overflow:hidden}.st-key-dca_chart>div,.st-key-dca_chart [data-testid="stFullScreenFrame"],.st-key-dca_chart [data-testid="stPlotlyChart"]{height:100%!important;min-height:0!important}
.sp-r{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:1px solid #273142;border-radius:14px;background:#121924;overflow:hidden}.sp-r>div{padding:13px 18px;border-left:1px solid #1f2835}.sp-r>div:first-child{border:0}
.sp-r .t{display:flex;gap:8px;align-items:center;font-size:14px;color:#a9b4c4;white-space:nowrap}.sp-r .t i{flex:none;width:16px;border-top:3px solid}.sp-r .v{font-size:clamp(19px,2.1vw,27px);font-weight:600;line-height:1.35;font-variant-numeric:tabular-nums;white-space:nowrap}.sp-r .p{font-size:15px;font-weight:600}
.sp-h{font-size:20px;font-weight:600;line-height:1.35;letter-spacing:-.005em}.sp-s{color:#a9b4c4;font-size:15px;line-height:1.5;margin-top:3px}.sp-now{font-size:14px;color:#a9b4c4;line-height:1.5}.sp-now b{color:#e7ebf2}
@media(max-width:767px){.st-key-dca_a [data-testid="stHorizontalBlock"]{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.st-key-dca_b [data-testid="stHorizontalBlock"]{grid-template-columns:minmax(0,1fr)}.st-key-dca_chart{height:300px!important}
.sp-r{grid-template-columns:1fr 1fr}.sp-r>div{padding:11px 14px;border:0}.sp-r>div+div+div{border-left:1px solid #1f2835}.sp-r>.in{grid-column:1/3;display:flex;gap:10px;align-items:center;border-bottom:1px solid #1f2835!important}.sp-r>.in .v{font-size:16px;margin-left:auto}.sp-r .v{font-size:23px}}</style>"""


def risk_facts():
    st.subheader("Was nach jeder Zone geschah")
    st.caption("Nur Daten ab März 2019. Der Score kannte an jedem Tag nur die Hochs und Tiefs davor. Mittlere Werte (Median) der folgenden 365 Tage.")
    st.dataframe(risk.outcome(e.price, R["score"], risk.TRAIN_END).round(0), hide_index=True, width="stretch")
    st.subheader("Bisherige Kauf- und Verkaufszonen")
    st.dataframe(risk.history(e.price, R["score"]).round(0), hide_index=True, width="stretch",
                 column_config={**{k: st.column_config.DateColumn(format="DD.MM.YYYY") for k in ("Beginn", "Ende")}, "Mittlerer Preis (USD)": st.column_config.NumberColumn(format="localized")})
    st.caption("„Danach“ zählt ab dem Ende der Phase, verglichen mit ihrem mittleren Preis. Phasen bis März 2019 gehören zur Lernzeit.")
    bottom_signs()
    st.subheader("So setzt sich der Score zusammen")
    for g, w in sorted(R["group"].items(), key=lambda x: -x[1]):
        v = R["parts"][g].iloc[-1]
        st.progress(0 if pd.isna(v) else int(v), text=f"{g}: Risiko {fmt(v, 0)}, zählt {w:.0f} %")


def plan_prices(name, money):
    """Tageskurse eines Werts, auf Wunsch in Euro umgerechnet."""
    p = raw[{"S&P 500": "SP500", "Nasdaq 100": "NASDAQ100"}[name]].ffill(limit=5) if name in ("S&P 500", "Nasdaq 100") else C["prices"][name]
    return p / raw.DEXUSEU.ffill() if money == "€" else p


def plan_signal(kind, name):
    """Risiko von 0 bis 100 je Tag. Für die Rechnung zählt später immer der Wert vom Vortag."""
    if kind == "Kurs-Risiko":
        return sparplan.own_risk(plan_prices(name, "$").dropna()).reindex(e.index)
    return (mood.reindex(e.index) if kind == "Fear & Greed" else R["score"]).ffill(limit=5)


def plan_page():
    st.html(SLIM + PLAN_CSS)
    plan_body()


@st.fragment
def plan_body():
    saved = st.session_state.get("dca_saved", {})  # Streamlit vergisst Eingaben beim Seitenwechsel, deshalb eine Kopie
    for k, v in PLAN_START.items():
        st.session_state.setdefault(k, saved.get(k, v))
    st.session_state.dca_saved = {k: st.session_state[k] for k in PLAN_START}
    names = [n for n in C["prices"] if C["prices"][n].notna().sum() > 60] + [n for n, c in (("S&P 500", "SP500"), ("Nasdaq 100", "NASDAQ100")) if c in raw]
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.title("Sparplan", width="content")
        for k in ("dca_signal", "dca_part", "dca_money"):  # das Menü entsteht im Browser erst beim Öffnen, deshalb die Werte jedes Mal mitschicken
            st.session_state[k] = st.session_state[k]
        with st.popover("Mehr", icon=":material/tune:", width="content"):
            kind = st.pills("Welches Risiko zählt?", ["Bitcoin-Risk", "Kurs-Risiko", "Fear & Greed"], required=True, key="dca_signal")
            st.caption({"Bitcoin-Risk": "Der Risk-Score von Halvora. Er zeigt, wie günstig Bitcoin ist, und die meisten Coins laufen im selben Takt.",
                        "Kurs-Risiko": "Vergleicht den Kurs des gewählten Werts mit seinem eigenen Jahresschnitt.", "Fear & Greed": "Die Stimmung am Kryptomarkt."}[kind])
            part = st.slider("Wie viel je Termin verkaufen? (% vom Bestand)", 5, 100, step=5, key="dca_part")
            money = st.segmented_control("Währung", ["€", "$"], required=True, key="dca_money")
    spans = {"Seit 2019": sparplan.FAIR, **{f"{n} Jahre" if n > 1 else "1 Jahr": e.index[-1] - pd.DateOffset(years=n) for n in (5, 3, 1)}, "Seit dem letzten Hoch": pd.Timestamp(signals.turns(e.price, "Top")[-1])}
    with st.container(border=True, key="dca_in"):
        with st.container(key="dca_a"):
            a, b, c, d = st.columns(4)
            name = a.selectbox("Was kaufst du?", names, key="dca_asset", format_func=lambda n: "Altcoin-Korb (Top 10)" if n == rotation.ALTS else n)
            rate = b.number_input(f"Rate in {money}", 1, 100000, step=25, key="dca_rate")
            rhythm = c.selectbox("Wie oft?", list(sparplan.RHYTHM), key="dca_rhythm")
            span = d.selectbox("Zeitraum", list(spans), key="dca_span")
        with st.container(key="dca_b"):
            a, b = st.columns(2)
            plan = a.segmented_control("Dein Plan", [sparplan.LOW, sparplan.OUT, sparplan.BOTH], required=True, key="dca_plan", width="stretch")
            if plan == sparplan.LOW:
                buy, sell = b.slider("Kaufen bis Risiko", 5, 95, step=5, key="dca_buy"), 100
            elif plan == sparplan.OUT:
                buy, sell = 20, b.slider("Verkaufen ab Risiko", 25, 100, step=5, key="dca_sell")
            else:
                buy, sell = b.slider("Kaufen bis und verkaufen ab Risiko", 0, 100, step=5, key="dca_zone")
            line = plan_signal(kind, name)
            today = line.dropna().iloc[-1] if line.notna().any() and (e.index[-1] - line.last_valid_index()).days <= 5 else np.nan
            act = "verkaufen" if plan != sparplan.LOW and today >= sell else "kaufen" if plan == sparplan.OUT or today <= buy else "abwarten"
            a.html('<div class="sp-now">' + {sparplan.LOW: "Kauft nur bei niedrigem Risiko, sonst wartet das Geld.", sparplan.OUT: "Kauft immer und verkauft, wenn das Risiko hoch ist.",
                                             sparplan.BOTH: "Kauft nur günstig und verkauft, wenn es teuer ist."}[plan] + "</div>")
            if not pd.isna(today):
                b.html(f'<div class="sp-now" style="margin-top:-8px">Risiko heute: {today:.0f}. Dein Plan würde <b>{act}</b>.</div>')
    price, known, first = plan_prices(name, money), line.shift(1), spans[span]
    shown = "den Altcoin-Korb" if name == rotation.ALTS else name
    begin = max(first, price.first_valid_index(), known.first_valid_index() or price.index[-1])
    price = price[begin:].dropna()
    if len(price) < 45 or len(sparplan.dates(price.index, rhythm)) < 2:
        return st.info(f"Für {shown} gibt es in diesem Zeitraum zu wenige Daten. Wähle einen längeren Zeitraum.")
    fix, own = (sparplan.run(p, price, known, rhythm=rhythm, rate=float(rate), buy=buy, sell=sell, part=part / 100) for p in (sparplan.FIX, plan))
    cash = lambda v: f"{fmt(v, 0)} {money}"
    gap = own["end"] - fix["end"]
    notes = [f"Gerechnet ab {begin:%m/%Y}, vorher fehlen Daten für {shown}."] if (begin - first).days > 7 else []
    if (price.index[-1] - price.index[0]).days < 360:
        notes.append("Weniger als ein Jahr sagt kaum etwas aus.")
    low = lambda x: f"{fmt(-x['worst'], 0)} % im Minus" if x["worst"] <= -.5 else "kaum im Minus"
    left, right = st.columns([2.6, 1], vertical_alignment="center")
    left.html('<div class="sp-h">' + (f"Dein Plan hätte {cash(abs(gap))} {'mehr' if gap > 0 else 'weniger'} gebracht als ein fester Sparplan." if abs(gap) >= 1 else "Beide Pläne hätten gleich viel gebracht.") + "</div>"
            f'<div class="sp-s">Im schlechtesten Moment: dein Plan {low(own)}, fester Sparplan {low(fix)}.' + "".join(f' <span style="color:#f0b35a">{n}</span>' for n in notes) + "</div>")
    view = right.segmented_control("Ansicht", ["Wert", "Käufe"], required=True, key="dca_view", label_visibility="collapsed", width="stretch")
    box = lambda t, color, x: (f'<div><div class="t"><i style="border-color:{color}"></i>{t}</div><div class="v">{cash(x["end"])}</div><div class="p" style="color:{COLD if x["plus"] >= 0 else HOT}">{signed(x["plus"])}</div></div>')
    st.html(f'<div class="sp-r"><div class="in"><div class="t"><i style="border-color:{GREY};border-top-style:dotted"></i>Eingezahlt</div><div class="v">{cash(fix["paid"])}</div><div class="sp-now">{fix["count"]} Raten</div></div>'
            + box("Fester Sparplan", PLAN_FIX, fix) + box("Dein Plan", PLAN_OWN, own) + "</div>")
    with st.container(key="dca_chart"):
        show(plan_lines(fix, own, cash) if view == "Wert" else plan_trades(own, price, cash, money), "stretch")
    if view != "Wert":
        st.caption("Dreiecke zeigen die Käufe (blau) und Verkäufe (rot) deines Plans. Je größer, desto höher der Betrag." +
                   (f" Gewinn aus Verkäufen: {cash(own['gain'])}, davon {cash(own['short'])} mit höchstens einem Jahr Haltezeit." if own["log"] and min(x[1] for x in own["log"]) < 0 else ""))
    with st.expander("So wird gerechnet"):
        st.write("- **Gleiches Geld für beide:** Jeder Plan bekommt zu jedem Termin dieselbe Rate. Was dein Plan nicht investiert, wartet als Bargeld und zählt zum Endwert.\n"
                 f"- **Wartendes Geld:** Bei niedrigem Risiko (deine Kaufgrenze, bei „{sparplan.OUT}“ 20) fließt zusätzlich zur Rate ein Viertel davon in den Kauf. Auch Verkaufserlöse werden so wieder angelegt.\n"
                 "- **Kein Blick in die Zukunft:** Entschieden wird mit dem Risiko vom Vortag. Gerechnet wird erst ab April 2019, denn die Jahre davor hat der Risk-Score schon beim Lernen gesehen.\n"
                 "- **Kosten:** 0,25 % Gebühr je Kauf und Verkauf sind drin, Steuern nicht.\n"
                 "- **Vorsicht:** Seit 2019 gab es nur wenige Hochs und Tiefs, und zur Wahl stehen vor allem Coins, die es heute noch gibt. Das schönt die Ergebnisse.")
    st.caption("Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")


def plan_lines(fix, own, cash):
    fig = go.Figure()
    for s, name, color, dash in ((fix["paid_line"], "Eingezahlt", GREY, "dot"), (fix["value"], "Fester Sparplan", PLAN_FIX, "solid"), (own["value"], "Dein Plan", PLAN_OWN, "solid")):
        s = pd.concat([s.iloc[:-1:max(len(s) // 900, 1)], s.iloc[-1:]])
        fig.add_scatter(x=s.index, y=s, name=name, line=dict(color=color, width=1.6 if dash == "dot" else 2.2, dash=dash), customdata=[cash(v) for v in s], hovertemplate="%{customdata}")
    fig.update_yaxes(tickformat=",.0f", rangemode="tozero")
    fig.update_xaxes(tickformat="%m/%Y", hoverformat="%d.%m.%Y")
    return fig.update_layout(showlegend=False)


def plan_trades(x, price, cash, money):
    fig = go.Figure(go.Scatter(x=price.index, y=price, name="Kurs", line=dict(color=GREY, width=1.6), customdata=[f"{auto(v)} {money}" for v in price], hovertemplate="%{customdata}"))
    big = max((abs(v) for _, v, _ in x["log"]), default=1)
    for label, color, symbol, side in (("Kauf", BLUE, "triangle-up", 1), ("Verkauf", "#e5383b", "triangle-down", -1)):
        t = [z for z in x["log"] if z[1] * side > 0]
        if t:
            fig.add_scatter(x=[z[0] for z in t], y=[z[2] for z in t], mode="markers", name=label, customdata=[cash(abs(z[1])) for z in t], hovertemplate="%{customdata}",
                            marker=dict(color=color, symbol=symbol, size=[(7 if len(x["log"]) < 200 else 3) + (12 if len(x["log"]) < 200 else 7) * (abs(z[1]) / big) ** .5 for z in t], line=dict(color="#0e131a", width=1)))
    fig.update_yaxes(type="log", tickformat=",.0f" if price.min() > 10 else ",.4~f", **({"dtick": "D2"} if price.max() / price.min() > 5 else {"nticks": 6}))
    fig.update_xaxes(range=[price.index[0], price.index[-1]], tickformat="%m/%Y", hoverformat="%d.%m.%Y")
    return fig.update_layout(showlegend=False)


@st.cache_resource(show_spinner=False, max_entries=1)
def portfolio_file(stand, built, etp):
    return ticker.portfolio(raw.DEXUSEU if "DEXUSEU" in raw else pd.Series(dtype=float))


def portfolio_page():
    st.html(SLIM)
    st.title("Portfolio")
    st.iframe(portfolio_file(KEY[0], built("portfolio.html"), bool(boerse.key())), height=900)


def liquidity_page():
    st.title("Liquidity-Risk")
    st.write("Zeigt, ob gerade viel oder wenig Geld im Finanzsystem unterwegs ist. **Niedrig** heißt: Geld ist reichlich da, das half Bitcoin oft. **Hoch** heißt: Geld ist knapp.")
    line = L["score"].dropna()
    if line.empty or (e.index[-1] - line.index[-1]).days > 14:
        return st.info("Die Liquiditätsdaten sind gerade nicht aktuell. Halvora versucht es beim nächsten Abruf erneut.")
    now, last = line.iloc[-1], line.index[-1]
    rank, change, level = (L[k].loc[last] for k in ("rank", "change", "level"))
    a, b = st.columns([1, 1], gap="medium")
    with a.container(border=True, height="stretch", vertical_alignment="center"):
        zone_dial(now, liquidity.ZONES, "0 viel Geld", "wenig Geld 100", "Liquidity-Risk")
        old = line.asof(last - pd.Timedelta(days=90))
        st.html(f'<div style="text-align:center;font-size:15px;line-height:1.5"><b>Vor drei Monaten: {old:.0f}.</b><br>'
                f'{"Geld ist seitdem knapper geworden." if now - old > 5 else "Es ist seitdem mehr Geld unterwegs." if now - old < -5 else "Seitdem kaum verändert."}</div>')
    word = lambda p: ("Rückenwind", COLD) if p < 30 else ("Gegenwind", HOT) if p > 70 else ("Neutral", "#e7ebf2")
    with b.container(border=True, height="stretch", vertical_alignment="center"):
        rows = ""
        for name, (_, unit, _, _) in liquidity.PARTS.items():
            if pd.isna(rank[name]):
                rows += f'<div class="lq"><div>{name}<span>fehlt zurzeit, zählt nicht mit</span></div></div>'
                continue
            step = f"{fmt(abs(change[name]), 2)} {'Prozentpunkte' if unit == '%' else 'Punkte'}" if name in ("Realzins 10 Jahre", "Finanzbedingungen") else f"{fmt(abs(change[name]), 1)} %"
            text, color = word(rank[name])
            rows += (f'<div class="lq"><div>{name}<span>{fmt(level[name], 0 if unit == "Mrd. $" else 2 if unit != "Punkte" or name == "Finanzbedingungen" else 1).replace("-", "−")} {unit}, '
                     f'{"+" if change[name] >= 0 else "−"}{step} in 3 Monaten</span></div><b style="color:{color}">{text}</b></div>')
        st.html("""<style>.lq{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 2px;border-top:1px solid #1f2835;font-size:15px}
.lq:first-of-type{border-top:0}.lq span{display:block;font-size:13px;color:#8b96a8;font-variant-numeric:tabular-nums}.lq b{font-weight:600;white-space:nowrap}</style>""" + rows)
    help_, brake = ([n for n in liquidity.PARTS if word(rank[n])[0] == w] for w in ("Rückenwind", "Gegenwind"))
    st.write(f"**Lage: {level_name(now, liquidity.ZONES)}.** " + (f"Gegenwind kommt von: {', '.join(brake)}. " if brake else "Zurzeit bremst nichts stark. ") + (f"Rückenwind kommt von: {', '.join(help_)}." if help_ else "Klaren Rückenwind gibt es nicht."))
    st.caption(f"Stand {last:%d.%m.%Y}. Quellen: FRED (US-Notenbank St. Louis) und Kote Charts. Blau heißt viel Geld, Rot heißt wenig Geld.")
    history = L["score"]["2013":].dropna()
    zone_chart("Bitcoin und die Liquidität", history, liquidity.ZONES, "liq_span", {"1 Jahr": 365, "4 Jahre": 1461, "10 Jahre": 3653, "Alles": 99999})
    st.caption("Oben der Bitcoin-Kurs in USD, gefärbt nach der Liquidität des Tages. Unten der Liquidity-Risk, gepunktet die Grenzen zu sehr locker (unter 30) und sehr knapp (ab 70).")

    st.subheader("So lief Bitcoin je nach Liquidität")
    span = st.segmented_control("Bitcoin danach, nach", list(feargreed.SPANS), default="3 Monate", required=True, key="liq_after")
    still(lambda: liquidity_facts(span, history), span)
    st.subheader("Die Bausteine im Verlauf")
    show_ = [n for n in liquidity.PARTS if L["level"][n].notna().sum() > 365]
    pick = st.pills("Reihe", show_, default=show_[0], required=True, label_visibility="collapsed", key="liq_line")
    still(lambda: liquidity_line(pick), pick)
    st.caption(liquidity.PARTS[pick][3] + ".")
    with st.expander("Wie wird der Liquidity-Risk berechnet?"):
        st.write("- **Sechs Gruppen, je eine Stimme:** Notenbanken, Geldmenge, Dollar, Zinsen, Kredit und Kryptomarkt.\n"
                 "- **Eine Regel für alle:** Wie stark hat sich der Wert in 13 Wochen verändert, verglichen mit den letzten vier Jahren? Entscheidend ist die Richtung, nicht die absolute Menge.\n"
                 "- **Nichts wurde an Bitcoin angepasst.** Die Gewichte sind gleich verteilt.\n"
                 "- **Kein Blick in die Zukunft:** Jeder Wert zählt erst ab seiner Veröffentlichung. Die Geldmenge M2 erscheint zum Beispiel fast zwei Monate nach Monatsbeginn.")
    with st.expander("Wie verlässlich ist das?"):
        st.write("- **Der Zusammenhang schwankt.** Bis 2022 war er deutlich, seitdem viel schwächer.\n"
                 "- **Er wirkt eher über Monate.** Auf ein Jahr gesehen sagt die Liquidität kaum etwas.\n"
                 "- **Wenige Phasen.** Tausende Tage klingen nach viel, dahinter stehen aber nur gut ein Dutzend Abschnitte.\n"
                 "- **Spätere Korrekturen:** Geldmenge und Finanzbedingungen werden nachträglich überarbeitet. Die Vergangenheit sieht dadurch etwas sauberer aus, als sie damals war.\n"
                 "- **China fehlt,** weil es keine aktuelle freie Datenreihe gibt.\n"
                 "- **Der Liquidity-Risk fließt nicht in den Risk-Score ein.**")
    st.caption("Vergangenes muss sich nicht wiederholen. Keine Anlageberatung.")


def liquidity_line(pick):
    s, unit = L["level"][pick]["2012":].dropna(), liquidity.PARTS[pick][1]
    fig = go.Figure(go.Scatter(x=s.index, y=s, line=dict(color=BLUE, width=2), hovertemplate="%{y:,.2f} " + unit + "<extra></extra>"))
    fig.update_yaxes(ticksuffix=" " + unit)
    fig.update_layout(dragmode=False)
    show(fig, 320)


def liquidity_facts(span, history):
    days, later = feargreed.SPANS[span], span.replace("Monate", "Monaten")
    loose, tight = liquidity.split(e.price, L["score"], days)
    if loose[2] and tight[2]:
        st.write(f"Nach lockerer Liquidität stand Bitcoin {later.replace('1 Monat', 'einen Monat').replace('1 Jahr', 'ein Jahr').replace('3 Monaten', 'drei Monate')} später in **{fmt(loose[0], 0)} %** der Fälle höher, nach knapper in **{fmt(tight[0], 0)} %**.")
        zone_table(feargreed.after(e.price["2013":], history, days, liquidity.ZONES), liquidity.ZONES, "Liquidität am Tag")
        st.caption(f"Der weiße Strich markiert einen beliebigen Tag. Mittlere Rendite: Median nach {later}, seit 2013.")
        new = liquidity.split(e.price, L["score"], days, "2023-01-01")
        if new[0][2] and new[1][2]:
            gap = new[0][0] - new[1][0]
            st.info(f"**Seit 2023:** nach lockerer Liquidität {fmt(new[0][0], 0)} % im Plus, nach knapper {fmt(new[1][0], 0)} %. " +
                    ("Der Zusammenhang besteht also weiter." if gap > 10 else "Der alte Zusammenhang ist in dieser Zeit nicht mehr zu sehen. Verlass dich deshalb nicht allein auf diesen Wert."))
    t = liquidity.phases(e.price, L["score"])
    if len(t):
        st.markdown("**Die großen Liquiditätsphasen**")
        done = t[~t["läuft"]]
        k, l = (done[done["Liquidität"] == n].Bitcoin for n in ("Knapp", "Locker"))
        st.write(f"In **{(l > 0).sum()} von {len(l)}** lockeren Phasen stieg Bitcoin, in den knappen in **{(k > 0).sum()} von {len(k)}**.")
        view = pd.DataFrame({"Liquidität": t["Liquidität"], "Von": t.Von, "Bis": t.Bis, "Tage": t.Tage, "Bitcoin in dieser Zeit": [signed(v) + (", läuft noch" if r else "") for v, r in zip(t.Bitcoin, t["läuft"])]})
        st.dataframe(view[::-1], hide_index=True, width="stretch", column_config={x: st.column_config.DateColumn(format="DD.MM.YYYY") for x in ("Von", "Bis")})
        st.caption("Knapp beginnt, wenn der 30-Tage-Schnitt 55 erreicht, locker bei 45. Phasen unter 30 Tagen sind weggelassen.")


def social_page():
    st.title("Social-Risk")
    st.write("Misst, wie viel Aufmerksamkeit Bitcoin bei normalen Leuten bekommt. **Niedrig** heißt: kaum jemand interessiert sich dafür. "
             "**Hoch** heißt: Hype, wie Ende 2017.")
    line = S["score"].dropna()
    old = (e.index[-1] - line.index[-1]).days if len(line) else None
    if old is None or old > 7:
        st.info("Die Social-Daten sind gerade nicht aktuell. Halvora versucht es beim nächsten Abruf erneut."
                if len(line) else "Die Social-Daten sind noch nicht geladen. Halvora versucht es beim nächsten Abruf erneut.")
        return
    now = line.iloc[-1]
    with st.container(border=True):
        gauge(now, social.ZONES, "Social-Risk")
        month = now - line.iloc[-31]
        st.write(f"Vor 30 Tagen: {now - month:.0f}. " + ("Das Interesse steigt." if month > 3 else "Das Interesse sinkt." if month < -3 else "Kaum verändert."))
    st.subheader("Zusammen mit dem Risk-Score")
    a, b = st.columns(2)
    card(a, "Risk-Score (On-Chain)", f"{score:.0f}", risk.ZONES[risk.zone(score)][2])
    card(b, "Social-Risk", f"{now:.0f}", social.ZONES[risk.zone(now)][2])
    st.write("Beide sind niedrig: Bitcoin ist historisch günstig, und das Interesse ist gering." if score < 40 and now < 40 else
             "Beide sind hoch: Bitcoin ist historisch teuer, und viele springen auf. Das ist die riskanteste Kombination." if score >= 60 and now >= 60 else
             "Bitcoin ist historisch teuer, aber ohne Hype. Ein niedriger Social-Risk ist dann keine Entwarnung." if score >= 60 else
             "Bitcoin ist historisch günstig, bekommt aber viel Aufmerksamkeit. Das kommt auch bei Kursstürzen vor." if score < 40 and now >= 60 else
             "Die beiden Werte ergeben zusammen kein eindeutiges Bild.")
    st.subheader("Kurs, gefärbt nach Social-Risk")
    risk_chart(S["score"], "social", "Social-Risk", social.ZONES)
    still(social_facts)
    st.subheader("So setzt sich der Social-Risk zusammen")
    st.write("Jede Gruppe wird mit ihren letzten vier Jahren verglichen.")
    latest = S["parts"].iloc[-1]
    total = sum(v for k, v in social.VOTES.items() if pd.notna(latest[k]))
    fear30 = S["fear"].dropna().tail(30).median() if S["fear"] is not None else np.nan
    about = {"Google-Suche": "Wie oft „bitcoin“ weltweit bei Google gesucht wird. Datenquelle: Google Trends.",
             "YouTube-Suche": "Wie oft „bitcoin“ weltweit auf YouTube gesucht wird. Datenquelle: Google Trends.",
             "Wikipedia": "Vier Messungen: " + ", ".join(f"{k} {fmt(v, 0)}" for k, v in S["detail"].iloc[-1].items()) + ".",
             "Angst und Gier": f"Fear & Greed Index von Alternative.me, zuletzt im Mittel {fmt(fear30, 0)} von 100. Enthält auch X."}
    for name, votes in social.VOTES.items():
        v = latest[name]
        if pd.isna(v):
            st.progress(0, text=f"{name}: fehlt zurzeit und zählt nicht mit")
        else:
            st.progress(int(v), text=f"{name}: {fmt(v, 0)}, zählt {votes / total * 100:.0f} %")
            st.caption(about[name])
    with st.expander("Wie verlässlich ist das?"):
        st.write("- **Aufmerksamkeit folgt meist dem Kurs.** Sie sagt ihn kaum voraus. Der Social-Risk zeigt die Stimmung, keinen Zeitpunkt.\n"
                 "- **Auch ein Absturz macht neugierig.** Hohe Werte bedeuten deshalb nicht immer Euphorie.\n"
                 "- **Ein Hoch geht auch ohne Hype.** Beim Rekord im Oktober 2025 wurde Bitcoin auf Wikipedia seltener nachgeschlagen als Ende 2022.\n"
                 "- **Google und YouTube kommen als Monatswerte.** Ein Monat zählt erst, wenn er vorbei ist. Plötzlicher Hype fällt dort später auf.\n"
                 "- **Gemessen wird die Suche auf YouTube,** nicht Aufrufe oder Abonnenten.\n"
                 "- **X steckt nur indirekt drin,** als kleiner Teil des Fear & Greed Index. Dieser besteht etwa zur Hälfte aus Kursschwankung und "
                 "Handelsvolumen, deshalb zählt er nur halb so viel wie die anderen Gruppen.\n"
                 "- **Reddit und TikTok fehlen.** Reddit beendet den offenen Datenzugang im März 2027, TikTok öffnet ihn nur für genehmigte Forschung.\n"
                 "- **Der Social-Risk fließt nicht in den Risk-Score ein.**")
        past = risk.outcome(e.price, S["score"], zones=social.ZONES).round(0)
        st.write("Was nach jeder Zone geschah, mittlere Werte (Median) der folgenden 365 Tage:")
        st.dataframe(past[past.Tage > 0], hide_index=True, width="stretch")
        st.caption("Keine Anlageberatung.")


def social_facts():
    st.subheader("Hat er frühere Hochs und Tiefs erkannt?")
    t = social.turns(e.price, S)
    tops, lows = t[t.Art == "Hoch"], t[t.Art == "Tief"]
    st.write(f"Bei **{(tops['Social-Risk'] >= 60).sum()} von {len(tops)} Hochs** war das Interesse groß (ab 60), "
             f"bei **{(lows['Social-Risk'] < 40).sum()} von {len(lows)} Tiefs** gering (unter 40).")
    st.dataframe(t.round(0).dropna(axis=1, how="all"), hide_index=True, width="stretch", column_config={"Tag": st.column_config.DateColumn(format="DD.MM.YYYY")})
    st.caption("Mit dem Wissen vom selben Tag, ohne Blick in die Zukunft. So wenige Fälle beweisen nichts.")
    st.subheader("So viele suchen nach Bitcoin")
    fig = go.Figure()
    for (name, s), c in zip(S["trends"].items(), (BLUE, "#e5383b")):
        s = s[s.index >= "2012-01"]
        fig.add_scatter(x=s.index.to_timestamp(), y=s, name=name, line=dict(color=c, width=1.8), hovertemplate="%{y:.0f}")
    if fig.data:
        fig.update_yaxes(range=[0, 104])
        show(fig, 320)
        st.caption("Suchbegriff „bitcoin“, weltweit, je Monat. 100 ist der stärkste Monat der jeweiligen Plattform. "
                   "Datenquelle: Google Trends (https://www.google.com/trends)")
    views = S["views"].dropna()
    if len(views):
        fig = go.Figure(go.Scatter(x=views.index, y=views, line=dict(color="#5cc8f5", width=1.6), hovertemplate="%{y:.1f} je 1 Mio.<extra></extra>"))
        fig.update_yaxes(type="log", tickvals=[10, 20, 50, 100, 200, 500], range=[np.log10(views.min() * .85), np.log10(views.max() * 1.15)])
        st.markdown("**Bitcoin auf Wikipedia nachgeschlagen**")
        show(fig, 260)
        st.caption("Aufrufe des englischen Artikels „Bitcoin“ je 1 Million Wikipedia-Aufrufe, 30-Tage-Median. Quelle: Wikimedia.")


def data_page():
    st.title("Datenprüfung")
    st.write("Halvora vergleicht wichtige Werte mit einer zweiten Quelle und rechnet sie nach.")
    st.dataframe(verify, hide_index=True, width="stretch")
    if boerse.key():
        st.caption(f"Börsenkurse für 3SIL (Sparcero): {boerse.status()}")
    if not HOSTED:
        st.subheader("Kote-Charts-Key")
        st.write("Für Gewinn-, Halter- und Whale-Daten. Kostenlos unter kotecharts.com/account. "
                 "Der Key wird nur auf diesem Computer gespeichert.")
        key = st.text_input("Key", type="password", label_visibility="collapsed")
        if st.button("Key speichern und Daten laden") and key.strip():
            data.save_key(key)
            refresh(force=True)
            st.rerun()
    st.subheader("Quellen")
    st.dataframe(status.rename(columns={"metric": "Daten", "source": "Quelle", "fetched": "Letzter Abruf", "error": "Fehler"}),
                 hide_index=True, width="stretch")
    if data.TIMES:
        st.caption("Dauer beim letzten Mal: " + ", ".join(f"{k} {fmt(v, 0 if v >= 10 else 1)} s" for k, v in data.TIMES.items()) + ".")
    st.subheader("Nicht enthalten")
    st.dataframe(pd.DataFrame(MISSING, columns=["Kennzahl", "Grund"]), hide_index=True, width="stretch")
    st.caption("Data: Kote Charts, kotecharts.com. Coin Metrics Community, Binance, Coinbase, Alternative.me, Google Trends (https://www.google.com/trends), Wikimedia (Wikipedia-Aufrufe, CC0), FRED. "
               "Coin Metrics und Kote Charts sind kostenlos nur nicht-kommerziell nutzbar.")


def legal(title, name):
    """Zeigt einen Rechtstext aus einer Textdatei. Zeilenumbrüche bleiben erhalten."""
    st.title(title)
    text = (Path(__file__).parent / name).read_text(encoding="utf-8")
    if re.search(r"\[[A-ZÄÖÜ]{3}", text):
        st.warning(f"Entwurf: In {name} fehlen noch Angaben.")
    st.markdown(re.sub(r"(?<=\S)\n(?=[^\n#-])", "  \n", text) if name == "impressum.md" else text)


def imprint_page():
    legal("Impressum", "impressum.md")


def privacy_page():
    legal("Datenschutz", "datenschutz.md")


@st.fragment(run_every="5m" if data.usable() else "30s")
def auto_update():
    """Lädt die Seite neu, sobald neue Daten gespeichert oder fällig sind."""
    if (stale() and not update_lock().locked()) or data.stand() != st.session_state.get("version"):
        st.rerun()


side = st.sidebar.container()
clicked = not HOSTED and st.sidebar.button("Daten aktualisieren", width="stretch")
st.sidebar.caption("Data: [Kote Charts](https://kotecharts.com), [Coin Metrics](https://coinmetrics.io), Binance, Hyperliquid, Bitget, Coinbase, Bitstamp, [CoinGecko](https://www.coingecko.com), [DefiLlama](https://defillama.com), Sparcero, Alternative.me, [Google Trends](https://www.google.com/trends), [Wikipedia](https://wikimedia.org), FRED, Weltbank, EIA, Robert Shiller, AlyawmGold. Keine Anlageberatung.")
if clicked or stale():
    refresh(force=clicked)
st.session_state.version = data.stand()
auto_update()

@st.cache_resource(show_spinner=False, max_entries=1)
def calculate(stand, day, files):
    """Einmal je Datenstand für alle Besucher. Die Seiten dürfen die Ergebnisse nur lesen, nicht verändern."""
    began = time.time()
    try:
        raw = data.load()[0]
    except Exception:
        raw = pd.DataFrame()
    if not {"PriceUSD", "CapMVRVCur"} <= set(raw.columns) or len(raw) < 1500:
        return None
    mood = raw.FearGreed.dropna() if "FearGreed" in raw else pd.Series(dtype=float)  # vor dem Kürzen auf den letzten Tagesschluss
    trends, problems = social.load_trends()
    raw = raw[raw.index <= raw.PriceUSD.last_valid_index()]
    raw = raw[raw.index >= "2010-07-18"].asfreq("D")
    e = extra.compute(raw, indicators.compute(raw))
    lage = pd.DataFrame({k: extra.lage(e[extra.column(k)]) for k in extra.CYCLE})
    out = raw, mood, trends, problems, e, risk.fit(raw, e), social.compute(raw, trends), lage, liquidity.compute(raw), rotation.compute(raw, e.price)
    data.TIMES["Auswertung"] = time.time() - began
    gc.unfreeze()
    gc.collect()
    gc.freeze()  # Streamlit räumt nach jedem Klick den Speicher auf. Was dauerhaft gebraucht wird, muss es nicht jedes Mal durchsehen.
    return out


tell("Auswertung wird berechnet …")
try:
    KEY = st.session_state.version, str(pd.Timestamp.now(tz="UTC").date()), social.stamp()
    result = calculate(*KEY)
    status = data.load_status()
except Exception:
    intro_done(False)  # Fehlermeldung nicht verdecken
    raise
if result is None:
    intro_done(False)
    st.info("Die Daten werden noch geladen. Die Seite aktualisiert sich gleich von selbst." if HOSTED else "Noch nicht genug Daten. Klicke links auf „Daten aktualisieren“.")
    if not status.empty:
        st.dataframe(status)
    st.stop()
raw, mood, trends, trend_problems, e, R, S, LAGE, L, C = result


@st.cache_resource(show_spinner=False, max_entries=1)
def verified(stand, day, files, fetched):
    return checks.run(raw, status, trends, trend_problems, e)


verify = verified(*KEY, status.to_json())
f = answers.facts(e)
score = R["score"].iloc[-1]
ph = answers.phase(f, score)
fear = mood.iloc[-1] if len(mood) else np.nan


MENU_CSS = """<style>[data-testid="stLayoutWrapper"]:has(>.st-key-boerse),[data-testid="stLayoutWrapper"]:has(>[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]>.st-key-boerse),[data-testid="stLayoutWrapper"]:has(>.st-key-kerzen),[data-testid="stLayoutWrapper"]:has(>[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]>.st-key-kerzen){display:none}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#111925 0%,#0c1118 60%)!important;border-right:1px solid #1c2532}
[data-testid="stSidebarNav"]{padding-top:0}[data-testid="stSidebarNavItems"]{padding-top:0}
[data-testid="stSidebarNav"] [data-testid="stNavSectionHeader"]{font-size:12px!important;font-weight:600;letter-spacing:.02em;color:#76849a!important;margin-top:10px;min-height:0;padding-top:4px;padding-bottom:3px}
[data-testid="stSidebarNav"] [data-testid="stNavSectionHeader"] *{font-size:12px!important;color:#76849a!important}
[data-testid="stSidebarNavLinkContainer"]{min-height:0}[data-testid="stSidebarNavItems"] li{margin:0!important}[data-testid="stSidebarNavItems"]>*{margin-top:7px!important}[data-testid="stSidebarNavLink"]{height:33px;border-radius:10px!important;padding:5px 10px!important;min-height:33px;gap:11px;margin:1px 0!important;background:transparent;transition:background .15s}
[data-testid="stSidebarNavLink"] span{color:#b6c1d1!important;font-size:15px}[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"]{color:#76849a!important;font-size:19px!important}
[data-testid="stSidebarNavLink"]:hover{background:#18212e!important}[data-testid="stSidebarNavLink"]:hover span{color:#fff!important}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:linear-gradient(90deg,#6ea8fe2e,#6ea8fe12)!important;box-shadow:inset 0 0 0 1px #6ea8fe38}
[data-testid="stSidebarNavLink"][aria-current="page"] span{color:#fff!important;font-weight:600}[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"]{color:#6ea8fe!important}
[class*="st-key-legal"] [data-testid="stElementContainer"],[class*="st-key-legal"] [data-testid="stPageLink"]{width:auto!important;flex:none!important}[class*="st-key-legal"] [data-testid="stPageLink"] a{padding:2px 10px 2px 0!important;min-height:0;background:none!important}[class*="st-key-legal"] [data-testid="stPageLink"] p{font-size:13px!important;color:#8b96a8}[class*="st-key-legal"] [data-testid="stPageLink"] a:hover p{color:#e7ebf2}[class*="st-key-legal"] [data-testid="stIconMaterial"]{display:none}
[data-testid="stSidebarUserContent"] [data-testid="stCaptionContainer"] p{font-size:12px;line-height:1.5;color:#6c788b}[data-testid="stSidebarUserContent"] [data-testid="stCaptionContainer"] a{color:#8b96a8}
</style>"""


def page(fn, title, icon, url, menu=True):
    return st.Page(fn, title=title, icon=f":material/{icon}:", url_path=url, visibility="visible" if menu else "hidden")


# Auffälligkeiten zeigt nur das Symbol neben „Datenprüfung“, die Startseite bleibt ruhig
check_icon = "warning" if (verify["Ergebnis"] == "auffällig").any() else "verified"
PAGES = {"heute": page(today, "Heute", "home", "heute"), "risk": page(risk_page, "Risk-Score", "speed", "risk"),
         "social": page(social_page, "Social-Risk", "groups", "social"), "liquid": page(liquidity_page, "Liquidity-Risk", "water_drop", "liquiditaet"),
         "chart": page(chart_page, "Chart", "candlestick_chart", "chart"), "zyklus": page(cycle_page, "Marktzyklus", "timeline", "zyklus"),
         "portfolio": page(portfolio_page, "Portfolio", "account_balance_wallet", "portfolio"),
         "sparplan": page(plan_page, "Sparplan", "savings", "sparplan"),
         "coins": page(coins_page, "Coins im Vergleich", "compare_arrows", "coins"),
         "stimmung": page(mood_page, "Fear & Greed", "mood", "fear-greed"),
         "analyse": page(analysis_page, "Analyse", "fact_check", "analyse"), "indikatoren": page(indicator_page, "Indikatoren", "show_chart", "indikatoren"),
         "daten": page(data_page, "Datenprüfung", check_icon, "daten"),
         "impressum": page(imprint_page, "Impressum", "gavel", "impressum", menu=False), "datenschutz": page(privacy_page, "Datenschutz", "shield", "datenschutz", menu=False)}
st.html(MENU_CSS + ("<style>:root{--top:2.4rem}</style>" if st.context.is_embedded else ""))
# Versteckte Felder mit Börsenkursen: der letzte Kurs für alle Seiten, noch während des Logos, die Kerzen nur dort, wo sie gebraucht werden
if boerse.key():
    @st.fragment(run_every="90s")
    def exchange():
        with st.container(key="boerse"):
            st.html(f'<div class="hv-boerse" hidden>{boerse.feed()}</div>')

    exchange()
intro_done()
current = st.navigation({"": [PAGES["heute"]],
                         "Risiko": [PAGES[k] for k in ("risk", "liquid", "social", "stimmung")],
                         "Markt": [PAGES[k] for k in ("chart", "zyklus", "coins")],
                         "Mein Geld": [PAGES[k] for k in ("portfolio", "sparplan")],
                         "Im Detail": [PAGES[k] for k in ("analyse", "indikatoren", "daten")],
                         "Rechtliches": [PAGES[k] for k in ("impressum", "datenschutz")]}, expanded=True)
with side.container(key="legal", horizontal=True, gap="small"):
    for k in ("impressum", "datenschutz"):
        st.page_link(PAGES[k], icon=None)
with quotes:
    st.page_link(PAGES["chart"])  # unsichtbar, darüber öffnet die Kursleiste den Chart auch bei geschlossenem Menü
if boerse.key():
    @st.fragment(run_every="15m" if boerse.STATE["fine"] else "20s")
    def candles():
        with st.container(key="kerzen"):
            st.html(f'<div class="hv-kerzen" hidden>{boerse.candles()}</div>')

    if current in (PAGES["chart"], PAGES["portfolio"]):
        candles()
current.run()
