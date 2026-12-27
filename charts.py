"""Interaktiver Kurschart: eigene Ansicht (Lightweight Charts, Apache 2.0) und TradingView-Widget."""
import json
from pathlib import Path

import pandas as pd

import coinlist

HERE = Path(__file__).parent


def asset(folder, name):
    """Datei im Unterordner oder, falls ohne Ordner hochgeladen, direkt daneben."""
    path = HERE / folder / name
    return path if path.exists() else HERE / name


OVERLAY = {  # Name, eigener Bereich unter dem Chart, Erklärung
    "realized_price": ("Einkaufspreis (Realized Price)", 0, "Was alle Besitzer im Schnitt bezahlt haben"),
    "lth_price": ("Einkaufspreis der Langzeithalter", 0, "LTH Realized Price, Coins ab 155 Tagen"),
    "balanced_price": ("Balanced Price", 0, "Lag historisch nahe an Tiefs"),
    "cvdd": ("Tief-Modell (CVDD)", 0, "Lag historisch nahe an Tiefs"),
    "terminal": ("Hoch-Modell (Terminal Price)", 0, "Lag historisch nahe an Hochs"),
    "mvrv_z": ("MVRV Z-Score", 1, "Hoch: teuer gegenüber dem Einstand"),
    "supply_profit_pct": ("Coins im Gewinn (%)", 1, "Um 50 % lagen frühere Tiefs")}
TV = {"Bitcoin (BTC)": "CRYPTO:BTCUSD", "Gold": "TVC:GOLD", "Silber": "TVC:SILVER", "Silber 3x (WisdomTree)": "LSE:3SIL", "S&P 500": "FOREXCOM:SPXUSD", "Nasdaq 100": "FOREXCOM:NSXUSD", "Strategy (MSTR)": "NASDAQ:MSTR",
      "Strive (ASST)": "NASDAQ:ASST", "Circle (CRCL)": "NYSE:CRCL", "Öl (WTI)": "TVC:USOIL",
      "Ethereum (ETH)": "CRYPTO:ETHUSD",
      "Solana (SOL)": "CRYPTO:SOLUSD", "Hyperliquid (HYPE)": "CRYPTO:HYPEHUSD", "Pump.fun (PUMP)": "CRYPTO:PUMPFUSD",
      "Raydium (RAY)": "CRYPTO:RAYUSD", "Aave (AAVE)": "CRYPTO:AAVEUSD", "Kaspa (KAS)": "CRYPTO:KASUSD", "Sui (SUI)": "CRYPTO:SUIUSD",
      "Fetch.ai (FET)": "CRYPTO:FETUSD", "dogwifhat (WIF)": "CRYPTO:WIFUSD", "Pendle (PENDLE)": "CRYPTO:PENDLEUSD"}
_PLACE = {"spot": "BINANCE:{}", "future": "BINANCE:{}.P", "bitget": "BITGET:{}"}  # für die übrigen Quellen gibt es bei TradingView kein sicher passendes Kürzel
TV.update({f'{c["name"]} ({c["k"]})': _PLACE[c["src"]].format(c["sym"]) for c in coinlist.COINS if c["src"] in _PLACE})


def tradingview(name):
    config = {"autosize": True, "symbol": TV[name], "interval": "D", "range": "ALL", "timezone": "Europe/Berlin", "theme": "dark",
              "style": "1", "locale": "de_DE", "allow_symbol_change": True, "hide_side_toolbar": False,
              "withdateranges": True, "studies": ["STD;SMA", "STD;RSI", "STD;MACD"]}
    return f"""<style>html,body{{height:100%;margin:0;background:#0e131a}}</style>
<div class="tradingview-widget-container" style="height:100%"><div class="tradingview-widget-container__widget" style="height:100%"></div>
<script src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>{json.dumps(config)}</script></div>"""


def pack(s):
    """Tageswerte platzsparend: erster Tag und dann ein Wert je Kalendertag, Lücken leer."""
    if not len(s):
        return []
    full = s.reindex(pd.date_range(s.index[0], s.index[-1], freq="D"))
    return {"t": int(s.index[0].timestamp()), "v": [None if v != v else float(f"{v:.6g}") for v in full.tolist()]}


def long_history(e):
    """Kurse aus der Zeit vor dem Binance-Start. Quellen: history/QUELLEN.md"""
    rows = lambda s: [[int(t.timestamp()), float(f"{v:.6g}")] for t, v in s.items()]
    days = pack
    read = lambda name: pd.read_csv(asset("history", name), index_col=0, parse_dates=True)["usd"]
    stocks = lambda s: days(s[s.index.dayofweek < 5].dropna())
    return {"BTC": {"daily": days(e.price[:"2017-08-31"].dropna())}, "ETH": {"daily": days(read("ethereum.csv"))},
            "GOLD": {"monthly": rows(read("gold.csv"))}, "SILBER": {"monthly": rows(read("silber.csv"))},
            "NDX": {"daily": stocks(e.ndx)}, "SPX": {"daily": stocks(e.spx), "monthly": rows(read("sp500.csv"))}, "OEL": {"daily": days(read("oel.csv"))}}


def coins():
    """Kryptowährungen im Chart, größter Marktwert zuerst: [Kürzel, Name, Quelle, Kürzel an der Börse]. Die ersten haben ihre Quelle schon im Chart selbst."""
    own = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "HYPE": "Hyperliquid", "PUMP": "Pump.fun", "RAY": "Raydium", "AAVE": "Aave", "KAS": "Kaspa", "SUI": "Sui", "FET": "Fetch.ai", "WIF": "dogwifhat", "PENDLE": "Pendle"}
    rows = {**{k: [k, n, "spot", k + "USDT"] for k, n in own.items()}, **{c["k"]: [c["k"], c["name"], c["src"], c["sym"]] for c in coinlist.COINS}}
    return [rows[k] for k in coinlist.ranked()]


def html(e, score, boerse=False):
    """Setzt Bibliothek und Halvora-Tageswerte in die Vorlage ein."""
    series = {k: (*meta, e[k]) for k, meta in OVERLAY.items()}
    series["risk"] = ("Risk-Score", 1, "Unter 20 Kaufzone, ab 80 Verkaufszone", score)
    out = {}
    for key, (name, pane, info, s) in series.items():
        s = s.dropna()
        s = s[s.index >= "2011-01-01"]  # davor liegen Einstandswerte fast bei null und verzerren die Skala
        if len(s):
            out[key] = {"name": name, "pane": pane, "info": info, "rows": pack(s)}
    page = (HERE / "chart.html").read_text(encoding="utf-8")
    page = page.replace("/*DATA*/{hal: {}, long: {}}", json.dumps({"hal": out, "long": long_history(e), "boerse": boerse, "coins": coins()}, separators=(",", ":")).replace("</", "<\\/"))
    return page.replace("/*LIB*/", asset("vendor", "lightweight-charts.js").read_text(encoding="utf-8"))
