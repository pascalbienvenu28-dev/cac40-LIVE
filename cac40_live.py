#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CAC40 Live - surveillance locale du CAC40 avec interface web.

Lance un serveur web local (http://127.0.0.1:5000) ouvert automatiquement
dans le navigateur. Analyse toutes les `interval_min` minutes entre
`start_time` et `end_time` (config.ini, modifiable depuis la fenetre).

Usage :
    python cac40_live.py            # mode normal (donnees Yahoo Finance)
    python cac40_live.py --demo     # mode demo hors ligne (donnees simulees)

Dependances : pip install flask yfinance
"""

import argparse
import configparser
import os
import random
import sys
import threading
import time
import webbrowser
from datetime import datetime, time as dtime, timedelta

from flask import Flask, jsonify, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.ini")

app = Flask(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def load_config():
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH)
    g, a = cp["general"], cp["alarm"]
    return {
        "interval_min": max(1, g.getint("interval_min", 5)),
        "start_time": g.get("start_time", "09:00"),
        "end_time": g.get("end_time", "17:30"),
        "days": min(10, max(1, g.getint("days", 5))),
        "depth": max(1, g.getint("depth", 10)),
        "market": g.get("market", "CAC 40"),
        "book_refresh_s": min(10, max(1, g.getint("book_refresh_s", 5))),
        "alarm_enabled": a.getboolean("enabled", True),
        "alarm_sound": a.getboolean("sound", True),
        "alarm_threshold": a.getfloat("threshold_pct", 2.0),
    }


def save_config(cfg):
    cp = configparser.ConfigParser()
    cp["general"] = {
        "interval_min": str(cfg["interval_min"]),
        "start_time": cfg["start_time"],
        "end_time": cfg["end_time"],
        "days": str(cfg["days"]),
        "depth": str(cfg["depth"]),
        "market": cfg.get("market", "CAC 40"),
        "book_refresh_s": str(cfg.get("book_refresh_s", 5)),
    }
    cp["alarm"] = {
        "enabled": str(cfg["alarm_enabled"]).lower(),
        "sound": str(cfg["alarm_sound"]).lower(),
        "threshold_pct": str(cfg["alarm_threshold"]),
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        cp.write(f)


CFG = load_config()

# ---------------------------------------------------------------------------
# Constituants du CAC40 : (mnémonique Yahoo, nom, ISIN).
# Table éditable : vérifier/corriger les ISIN marqués A_VERIFIER.
# ---------------------------------------------------------------------------

STOCKS = [
    {"ticker": "AC",    "name": "Accor",                       "isin": "FR0000120404"},
    {"ticker": "AI",    "name": "Air Liquide",                 "isin": "FR0000120073"},
    {"ticker": "AIR",   "name": "Airbus",                      "isin": "NL0000235190"},
    {"ticker": "MT",    "name": "ArcelorMittal",               "isin": "LU2598331196"},
    {"ticker": "CS",    "name": "AXA",                         "isin": "FR0000120628"},
    {"ticker": "BNP",   "name": "BNP Paribas",                 "isin": "FR0000131104"},
    {"ticker": "EN",    "name": "Bouygues",                    "isin": "FR0000120503"},
    {"ticker": "CAP",   "name": "Capgemini",                   "isin": "FR0000125338"},
    {"ticker": "CA",    "name": "Carrefour",                   "isin": "FR0000120740"},
    {"ticker": "ACA",   "name": "Crédit Agricole",             "isin": "FR0000045072"},
    {"ticker": "BN",    "name": "Danone",                      "isin": "FR0000120644"},
    {"ticker": "DSY",   "name": "Dassault Systèmes",           "isin": "FR0014003TT8"},
    {"ticker": "EDEN",  "name": "Edenred",                     "isin": "A_VERIFIER"},
    {"ticker": "EL",    "name": "EssilorLuxottica",            "isin": "FR0000121667"},
    {"ticker": "RMS",   "name": "Hermès",                      "isin": "FR0000052292"},
    {"ticker": "KER",   "name": "Kering",                      "isin": "FR0000121485"},
    {"ticker": "OR",    "name": "L'Oréal",                     "isin": "FR0000120321"},
    {"ticker": "LR",    "name": "Legrand",                     "isin": "FR0010307819"},
    {"ticker": "MC",    "name": "LVMH",                        "isin": "FR0000121014"},
    {"ticker": "ORANGE","name": "Orange",                      "isin": "FR0000133308"},
    {"ticker": "RI",    "name": "Pernod Ricard",               "isin": "FR0000120693"},
    {"ticker": "PUB",   "name": "Publicis",                    "isin": "FR0000130577"},
    {"ticker": "RNO",   "name": "Renault",                     "isin": "FR0000120014"},
    {"ticker": "SAF",   "name": "Safran",                      "isin": "FR0000073272"},
    {"ticker": "SGO",   "name": "Saint-Gobain",                "isin": "FR0000125007"},
    {"ticker": "SAN",   "name": "Sanofi",                      "isin": "FR0000120578"},
    {"ticker": "SU",    "name": "Schneider Electric",          "isin": "FR0000121972"},
    {"ticker": "STLA",  "name": "Stellantis",                  "isin": "A_VERIFIER"},
    {"ticker": "STM",   "name": "STMicroelectronics",          "isin": "NL0000226223"},
    {"ticker": "TEP",   "name": "Teleperformance",             "isin": "A_VERIFIER"},
    {"ticker": "HO",    "name": "Thales",                      "isin": "A_VERIFIER"},
    {"ticker": "TTE",   "name": "TotalEnergies",               "isin": "FR0000120271"},
    {"ticker": "URW",   "name": "Unibail-Rodamco-Westfield",   "isin": "A_VERIFIER"},
    {"ticker": "VIE",   "name": "Veolia",                      "isin": "FR0000124141"},
    {"ticker": "DG",    "name": "Vinci",                       "isin": "FR0000125486"},
    {"ticker": "VIL",   "name": "Vivendi",                     "isin": "FR0000127771"},
    {"ticker": "WLN",   "name": "Worldline",                   "isin": "A_VERIFIER"},
    {"ticker": "ML",    "name": "Michelin",                    "isin": "FR0000121261"},
    {"ticker": "BVI",   "name": "Bureau Veritas",              "isin": "FR0006174348"},
    {"ticker": "ALO",   "name": "Alstom",                      "isin": "FR0010220475"},
    {"ticker": "ERF",   "name": "Eurofins Scientific",         "isin": "FR0014000MR3"},
    {"ticker": "ENGI",  "name": "Engie",                       "isin": "FR0010208488"},
    {"ticker": "GLE",   "name": "Société Générale",            "isin": "FR0000130809"},
]

# ---------------------------------------------------------------------------
# Indices Euronext (listes indicatives, éditables) et listes perso/historique.
# ---------------------------------------------------------------------------

# Liste SBF 120 indicative (~110+ valeurs Euronext Paris, hors CAC 40) — éditable.
_SBF120_EXTRA = [
    "AF", "AM", "AMUN", "ATE", "AKE", "ADP", "ALTA", "ATO", "BEN", "BOL", "BON",
    "BIO", "BUR", "CO", "COV", "COX", "CRI", "DBG", "EDF", "ELIS", "ENGI", "ERA",
    "EXL", "FGR", "FDJ", "FRVIA", "GAM", "GBT", "GFC", "GLE", "GND", "GOE", "GTT",
    "HAV", "ICAD", "ILD", "IPN", "IPS", "ITP", "JC", "LI", "FII", "MANU", "MDM",
    "MMT", "MTU", "NEOEN", "NEX", "NK", "NXI", "OPN", "POM", "RCO", "RUI", "RXL",
    "SCR", "SO", "SOP", "SPIE", "SW", "TE", "TF1", "TRI", "UBI", "VAC", "VCT",
    "VK", "WAGA", "GET",
]
INDICES = {
    "CAC 40": [s["ticker"] for s in STOCKS],
    "SBF 120": [s["ticker"] for s in STOCKS] + [t for t in _SBF120_EXTRA if t not in {s["ticker"] for s in STOCKS}],
    "CAC Small": ["NEOEN", "ALESK", "ESK", "TRI", "WAGA", "BEN", "BON", "MANU", "MDM", "OPN", "GOE"],
}
LISTS_PATH = os.path.join(BASE_DIR, "lists.json")


def load_lists():
    if os.path.exists(LISTS_PATH):
        import json
        try:
            with open(LISTS_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            try:
                os.replace(LISTS_PATH, LISTS_PATH + ".bak")
            except Exception:
                pass
    return {"custom": {}, "history": []}


def save_lists(l):
    import json
    with open(LISTS_PATH, "w", encoding="utf-8") as f:
        json.dump(l, f, ensure_ascii=False, indent=1)


_NAME_CACHE = {}


def current_universe():
    m = CFG.get("market", "CAC 40")
    if m in INDICES:
        out = []
        for t in INDICES[m]:
            s = next((s for s in STOCKS if s["ticker"] == t), None)
            if s:
                out.append({"ticker": t, "name": s["name"], "isin": s["isin"]})
            else:
                if t not in _NAME_CACHE:
                    try:
                        q = quote_one(t)
                    except Exception:
                        q = {}
                    _NAME_CACHE[t] = (q.get("name") or t, q.get("isin") or "")
                n, i = _NAME_CACHE[t]
                out.append({"ticker": t, "name": n, "isin": i})
        return out
    return STOCKS


# ---------------------------------------------------------------------------
# Couche d'acces aux donnees.
# Remplaçable : substituer fetch_all / fetch_intraday / fetch_order_book par
# un vrai fournisseur (Euronext, courtier...). Yahoo Finance n'expose pas le
# carnet d'ordres reel des actions Euronext : fetch_order_book fournit un
# carnet simule autour du dernier cours (champ "simulated": true).
# ---------------------------------------------------------------------------

DEMO = "--demo" in sys.argv

_state = {"rows": [], "alerts": [], "last_update": None,
          "source": "demo" if DEMO else "yahoo", "error": None}
_lock = threading.Lock()


def fetch_all():
    """Lignes : ticker, name, isin, price, pct_day, pct_j1..pct_jn.

    pct_day = variation du dernier cours vs cloture precedente ;
    pct_jk  = variation du jour -k par rapport au jour d'avant.
    """
    if DEMO:
        rows = []
        for s in current_universe():
            pct_day = round(random.uniform(-3.5, 3.5), 2)
            price = round(random.uniform(20, 500) * (1 + pct_day / 100), 2)
            row = {"ticker": s["ticker"], "name": s["name"], "isin": s["isin"],
                   "price": price, "pct_day": pct_day}
            for k in range(1, CFG["days"] + 1):
                row[f"pct_j{k}"] = round(random.uniform(-2.5, 2.5), 2)
            row["pct_range"] = round(sum(row[f"pct_j{k}"] for k in range(1, CFG["days"] + 1)), 2)
            rows.append(row)
        return rows
    import yfinance as yf

    def build_row(s, h):
        if len(h) < CFG["days"] + 2:
            return None
        last = float(h.iloc[-1])
        prev_close = float(h.iloc[-2])
        row = {"ticker": s["ticker"], "name": s["name"], "isin": s["isin"],
               "price": round(last, 2),
               "pct_day": round((last / prev_close - 1) * 100, 2)}
        for k in range(1, CFG["days"] + 1):
            row[f"pct_j{k}"] = round(
                (float(h.iloc[-1 - k]) / float(h.iloc[-2 - k]) - 1) * 100, 2)
        row["pct_range"] = round(sum(row[f"pct_j{k}"] for k in range(1, CFG["days"] + 1)), 2)
        return row

    tickers = [s["ticker"] + ".PA" for s in current_universe()]
    hist = yf.download(tickers, period="1mo", interval="1d", group_by="ticker",
                       auto_adjust=False, progress=False)
    rows = []
    for s in current_universe():
        try:
            r = build_row(s, hist[s["ticker"] + ".PA"]["Close"].dropna())
            if r:
                rows.append(r)
        except Exception:
            pass
    # Repli individuel pour les valeurs dont le telechargement groupe a echoue
    got = {r["ticker"] for r in rows}
    for s in current_universe():
        if s["ticker"] in got:
            continue
        try:
            h = yf.Ticker(s["ticker"] + ".PA").history(period="1mo", interval="1d")["Close"].dropna()
            r = build_row(s, h)
            if r:
                rows.append(r)
        except Exception:
            continue
    return rows


def fetch_intraday(ticker):
    """Barres OHLC pour le graphique : [[label, open, high, low, close], ...]
    Couvre J-config jours (barres daily) + la seance du jour (barres 1 min),
    pour permettre le zoom du graphique jusqu'au jour de la config."""
    if DEMO:
        bars, p = [], random.uniform(50, 400)
        for k in range(CFG["days"], 0, -1):
            d = (datetime.now() - timedelta(days=k)).strftime("%d/%m")
            o = p; p *= 1 + random.uniform(-0.02, 0.02)
            bars.append([d, round(o, 2), round(max(o, p) * 1.005, 2),
                         round(min(o, p) * 0.995, 2), round(p, 2)])
        for m in range(9 * 60, 17 * 60 + 31, 5):
            o = p; p *= 1 + random.uniform(-0.002, 0.002)
            bars.append([f"{m // 60:02d}:{m % 60:02d}", round(o, 2), round(max(o, p) * 1.001, 2),
                         round(min(o, p) * 0.999, 2), round(p, 2)])
        return bars
    import yfinance as yf
    t = yf.Ticker(ticker + ".PA")
    today = datetime.now().date()
    bars = []
    for ts, r in t.history(period=f"{CFG['days'] + 2}d", interval="1d").iterrows():
        if r["Close"] != r["Close"] or ts.date() == today:
            continue
        bars.append([ts.strftime("%d/%m"), round(float(r["Open"]), 2), round(float(r["High"]), 2),
                     round(float(r["Low"]), 2), round(float(r["Close"]), 2)])
    for ts, r in t.history(period="1d", interval="1m").iterrows():
        if r["Close"] != r["Close"]:
            continue
        bars.append([ts.strftime("%H:%M"), round(float(r["Open"]), 2), round(float(r["High"]), 2),
                     round(float(r["Low"]), 2), round(float(r["Close"]), 2)])
    return bars


def search_market(q):
    """Recherche par nom OU mnémonique sur Euronext Paris (via yfinance.Search)."""
    if DEMO:
        demo = {"VK": ("Vallourec", "VK"), "VALLOUREC": ("Vallourec", "VK"),
                "AIR FRANCE": ("Air France-KLM", "AF"), "AIRFRANCE": ("Air France-KLM", "AF"),
                "AF": ("Air France-KLM", "AF")}
        u = q.upper().strip()
        if u in demo:
            n, t = demo[u]
            return [{"ticker": t, "name": n, "isin": "", "price": None}]
        return [{"ticker": u, "name": f"{u} (simulé)", "isin": "", "price": None}]
    import yfinance as yf
    out = []
    try:
        res = yf.Search(q, max_results=10).quotes
    except Exception:
        res = []
    for qt in res:
        if qt.get("quoteType") != "EQUITY":
            continue
        sym = qt.get("symbol", "")
        if not sym.endswith(".PA"):
            continue
        out.append({"ticker": sym[:-3], "name": qt.get("shortname") or qt.get("longname") or sym,
                    "isin": "", "price": qt.get("regularMarketPrice")})
    return out


def quote_one(ticker):
    """Ligne de donnees pour un actif quelconque (utilise par la recherche)."""
    sym = ticker.upper()
    if not sym.endswith(".PA"):
        sym += ".PA"
    if DEMO:
        return {"ticker": ticker.upper(), "name": sym, "isin": "",
                "price": round(random.uniform(5, 300), 2),
                "pct_day": round(random.uniform(-3, 3), 2),
                "pct_range": round(random.uniform(-8, 8), 2),
                **{f"pct_j{k}": round(random.uniform(-2.5, 2.5), 2) for k in range(1, CFG["days"] + 1)}}
    import yfinance as yf
    t = yf.Ticker(sym)
    empty = {"ticker": ticker.upper(), "name": sym, "isin": "", "price": 0.0,
             "pct_day": 0.0, "pct_range": 0.0,
             **{f"pct_j{k}": 0.0 for k in range(1, CFG["days"] + 1)}}
    try:
        h = t.history(period="1mo", interval="1d")["Close"].dropna()
    except Exception:
        return empty
    if len(h) < CFG["days"] + 2:
        return empty
    last, prev = float(h.iloc[-1]), float(h.iloc[-2])
    try:
        name = t.info.get("shortName") or sym
        isin = t.info.get("isin") or ""
    except Exception:
        name, isin = sym, ""
    row = {"ticker": ticker.upper(), "name": name, "isin": isin, "price": round(last, 2),
           "pct_day": round((last / prev - 1) * 100, 2)}
    for k in range(1, CFG["days"] + 1):
        row[f"pct_j{k}"] = round((float(h.iloc[-1 - k]) / float(h.iloc[-2 - k]) - 1) * 100, 2)
    row["pct_range"] = round(sum(row[f"pct_j{k}"] for k in range(1, CFG["days"] + 1)), 2)
    return row


def fetch_order_book(ticker):
    """Carnet : {bids, asks} chacun [[prix, qte], ...] tries par prix décroissant.

    Carnet simule autour du dernier cours (Yahoo ne fournit pas le carnet
    reel Euronext). Remplacer par l'appel au fournisseur reel si besoin.
    """
    price = 100.0
    with _lock:
        for r in _state["rows"]:
            if r["ticker"] == ticker:
                price = r["price"]
                break
    d = CFG["depth"]
    step = price * 0.0004
    bids = [[round(price - step * (i + 1), 2), random.randint(100, 5000)] for i in range(d)]
    asks = [[round(price + step * (i + 1), 2), random.randint(100, 5000)] for i in range(d)]
    last_trade = {"bid": bids[0][0], "ask": asks[0][0],
                  "price": round((bids[0][0] + asks[0][0]) / 2, 2),
                  "qty": random.randint(50, 3000)}
    return {"bids": bids, "asks": asks, "price": price, "simulated": True,
            "last_trade": last_trade}


def refresh():
    try:
        rows = fetch_all()
    except Exception as e:
        with _lock:
            _state["error"] = str(e)
        return
    alerts = [r["ticker"] for r in rows if abs(r["pct_day"]) >= CFG["alarm_threshold"]]
    with _lock:
        _state["rows"] = rows
        _state["alerts"] = alerts
        _state["last_update"] = datetime.now().strftime("%H:%M:%S")
        _state["error"] = None


def in_window():
    now = datetime.now().time()
    sh, sm = map(int, CFG["start_time"].split(":"))
    eh, em = map(int, CFG["end_time"].split(":"))
    return dtime(sh, sm) <= now <= dtime(eh, em)


def scheduler():
    while True:
        if in_window():
            refresh()
        time.sleep(CFG["interval_min"] * 60)


# ---------------------------------------------------------------------------
# API + page web
# ---------------------------------------------------------------------------

INDEX_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>CAC40 Live</title>
<style>
 :root { --green:#0a8f4a; --red:#c62828; --blue:#1f5fd0; --bg:#e8ebf0; --panel:#fff; --line:#d3d8e0; }
 * { box-sizing:border-box; font-family:'Segoe UI',Arial,sans-serif; }
 body { margin:0; background:var(--bg); color:#1c2230; }
 header { background:#2d3748; color:#fff; padding:10px 18px; display:flex; align-items:center; gap:18px; }
 header h1 { font-size:19px; margin:0; flex:1; }
 header .stat { font-size:13px; color:#cbd5e0; }
 #cfgBtn { background:var(--blue); color:#fff; border:0; border-radius:6px; padding:7px 14px; cursor:pointer; }
 #main { display:flex; gap:12px; padding:12px; align-items:flex-start; }
 #tableWrap { flex:1; background:var(--panel); border:1px solid var(--line); border-radius:8px; overflow:auto; max-height:86vh; }
 table { border-collapse:collapse; width:100%; font-size:13px; }
 th { position:sticky; top:0; background:#eef1f6; cursor:pointer; user-select:none; padding:8px 10px; border-bottom:2px solid var(--line); white-space:nowrap; text-align:right; }
 th:first-child, td:first-child { text-align:left; }
 th .arrow { color:var(--blue); }
 td { padding:6px 10px; border-bottom:1px solid #eceff4; text-align:right; white-space:nowrap; }
 tr.sel td { background:#dbeafe; }
 tr:hover td { background:#f1f5ff; cursor:pointer; }
 tr.alarm td { animation:flash 1s infinite; }
 @keyframes flash { 50% { background:#fde2e2; } }
 .up { color:var(--green); } .down { color:var(--red); }
 .hl { font-weight:bold; font-size:14.5px; }
 .mini { border:1px solid var(--line); background:#f5f7fa; border-radius:4px; cursor:pointer; font-size:12px; padding:1px 7px; }
 #side { width:540px; min-width:400px; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px; display:none; }
 #side h2 { margin:0 0 4px; font-size:16px; }
 #side .isin { color:#667; font-size:12px; margin-bottom:8px; }
 #chart { width:100%; height:150px; border:1px solid var(--line); border-radius:6px; margin-bottom:10px; }
 .book { display:flex; gap:8px; }
 .bookCol { flex:1; }
 .bookCol h3 { margin:0 0 4px; font-size:13px; text-align:center; }
 .bids h3 { color:var(--green); } .asks h3 { color:var(--red); }
 .bookCol table th { position:static; font-size:11px; padding:4px 6px; }
 .bookCol td { font-size:12px; padding:3px 6px; }
 .spread { text-align:center; font-size:12px; background:#fff3c4; border-radius:4px; margin:6px 0; padding:3px; }
 #modal { display:none; position:fixed; inset:0; background:rgba(0,0,0,.45); }
 #modal .box { background:#fff; width:440px; margin:60px auto; border-radius:10px; padding:18px; }
 #modal label { display:block; font-size:13px; margin:10px 0 3px; }
 #modal input[type=text], #modal input[type=number] { width:100%; padding:6px; border:1px solid var(--line); border-radius:5px; }
 #modal .radios label { display:inline-block; margin-right:14px; font-size:13px; }
 #modal .actions { margin-top:14px; text-align:right; }
 #modal button { padding:7px 16px; border-radius:6px; border:0; cursor:pointer; }
 #saveCfg { background:var(--blue); color:#fff; margin-right:8px; }
 #cancelCfg { background:#ddd; }
</style>
</head>
<body>
<header>
  <h1>CAC40 Live — surveillance en temps réel</h1>
  <select id="market" title="Marché / indice" style="padding:7px;border-radius:6px;border:0;"></select>
  <input id="search" type="text" placeholder="Rechercher une valeur..." style="padding:7px 10px;border-radius:6px;border:0;width:200px;">
  <select id="lists" title="Listes enregistrées" style="padding:7px;border-radius:6px;border:0;"></select>
  <button id="addList" title="Créer une liste depuis la recherche courante" style="padding:7px 10px;border-radius:6px;border:0;cursor:pointer;">＋</button>
  <span class="stat" id="status"></span>
  <button id="cfgBtn">⚙ Configurer</button>
</header>
<div id="main">
  <div id="tableWrap"><table id="tbl">
    <thead><tr id="headRow"></tr></thead>
    <tbody id="body"></tbody>
  </table></div>
  <div id="side">
    <h2 id="sideTitle"></h2>
    <div class="isin" id="sideIsin"></div>
    <svg id="chart" viewBox="0 0 500 150" preserveAspectRatio="none"></svg>
    <div class="book">
      <div class="bookCol bids"><h3>DEMANDES (achat)</h3><table>
        <thead><tr><th data-side="bids" data-key="0">Prix</th><th data-side="bids" data-key="1">Qté</th></tr></thead>
        <tbody id="bidsBody"></tbody></table></div>
      <div class="bookCol asks"><h3>OFFRES (vente)</h3><table>
        <thead><tr><th data-side="asks" data-key="0">Prix</th><th data-side="asks" data-key="1">Qté</th></tr></thead>
        <tbody id="asksBody"></tbody></table></div>
    </div>
    <div class="spread" id="spread"></div>
    <div class="spread" id="lastTrade" style="background:#e2f0e9;"></div>
  </div>
</div>

<div id="modal"><div class="box">
  <h2>Configuration</h2>
  <label>Intervalle entre analyses (min)</label><input id="c_interval" type="number" min="1" max="60">
  <label>Heure de début (HH:MM)</label><input id="c_start" type="text" placeholder="09:00">
  <label>Heure de fin (HH:MM)</label><input id="c_end" type="text" placeholder="17:30">
  <label>Nombre de jours pour les colonnes % (1–10, soit 2 semaines max)</label><input id="c_days" type="number" min="1" max="10">
  <label>Profondeur du carnet d'ordres</label><input id="c_depth" type="number" min="1" max="50">
  <label>Rafraîchissement du carnet d'ordres (1–10 s)</label><input id="c_book" type="number" min="1" max="10">
  <label>Seuil d'alarme (% de variation du jour)</label><input id="c_thresh" type="number" step="0.1" min="0">
  <label>Alarme visuelle active ?</label>
  <div class="radios"><label><input type="radio" name="al" value="1"> Oui</label>
  <label><input type="radio" name="al" value="0"> Non</label></div>
  <label>Alarme sonore active ?</label>
  <div class="radios"><label><input type="radio" name="sd" value="1"> Oui</label>
  <label><input type="radio" name="sd" value="0"> Non</label></div>
  <div class="actions"><button id="cancelCfg">Annuler</button><button id="saveCfg">Enregistrer</button></div>
</div></div>

<script>
let DATA = [], CFG = {}, sortKey = null, sortDir = 1, selected = null, prevAlerts = [];
let bookSort = {bids: {key: 0, dir: -1}, asks: {key: 0, dir: -1}};

function pct(v){ return `<span class="${v>=0?'up':'down'}">${v>=0?'+':''}${v.toFixed(2)} %</span>`; }

function buildHead(){
  const cols = [['name','Action',0], ['price','Cours',1], ['pct_day','% Jour',1], ['pct_range','% / J-'+CFG.days,1]];
  for(let k=1;k<=CFG.days;k++) cols.push(['pct_j'+k, '% J-'+k, 0]);
  cols.push(['isin','ISIN',0], ['ticker','Mnémonique',0], ['','＋',0]);
  document.getElementById('headRow').innerHTML = cols.map(c =>
    `<th class="${c[2]?'hl':''}" data-key="${c[0]}">${c[1]} <span class="arrow">${sortKey===c[0]?(sortDir>0?'▲':'▼'):''}</span></th>`).join('');
  document.querySelectorAll('#headRow th').forEach(th => th.onclick = () => {
    const k = th.dataset.key;
    if(!k) return;
    if(sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = 1; }
    buildHead(); render();
  });
}

let remoteResults = [], viewList = null, customLists = {}, historyRows = [], historyTickers = [];
function matches(r, q){ return r.name.toLowerCase().includes(q) || r.ticker.toLowerCase().includes(q) || (r.isin||'').toLowerCase().includes(q); }
function render(){
  const q = (document.getElementById('search').value||'').trim().toLowerCase();
  let base = DATA;
  if(viewList === '__history__') base = historyRows;
  else if(viewList) base = DATA.filter(r => (customLists[viewList]||[]).includes(r.ticker));
  let rows = base.filter(r => !q || matches(r, q));
  if(q && !viewList) rows = rows.concat(remoteResults.filter(r => matches(r, q) && !DATA.some(d => d.ticker === r.ticker)));
  if(sortKey) rows.sort((a,b) => {
    const x = a[sortKey], y = b[sortKey];
    return (typeof x === 'string' ? x.localeCompare(y) : x - y) * sortDir;
  });
  document.getElementById('body').innerHTML = rows.map(r => {
    let cells = `<td>${r.name}</td><td class="hl">${(r.price||0).toFixed(2)} €</td><td class="hl">${pct(r.pct_day||0)}</td><td class="hl">${pct(r.pct_range||0)}</td>`;
    for(let k=1;k<=CFG.days;k++) cells += `<td>${pct(r['pct_j'+k]||0)}</td>`;
    cells += `<td>${r.isin||''}</td><td>${r.ticker}</td><td><button class="mini" title="Enregistrer dans une liste">＋</button></td>`;
    const alarm = CFG.alarm_enabled && CFG.alerts && CFG.alerts.includes(r.ticker) ? 'alarm' : '';
    const sel = selected === r.ticker ? 'sel' : '';
    const rem = remoteResults.some(x => x.ticker === r.ticker) && !DATA.some(d => d.ticker === r.ticker) ? ' data-remote="1"' : '';
    return `<tr class="${alarm} ${sel}" data-t="${r.ticker}"${rem}>${cells}</tr>`;
  }).join('');
  document.querySelectorAll('#body tr').forEach(tr => tr.onclick = () => tr.dataset.remote ? addRemote(tr.dataset.t) : select(tr.dataset.t));
  document.querySelectorAll('#body tr .mini').forEach(b => b.onclick = e => {
    e.stopPropagation(); saveToList(b.closest('tr').dataset.t);
  });
}
async function saveToList(t){
  const l = await (await fetch('/api/lists')).json();
  const names = Object.keys(l.custom);
  const choice = prompt(`Enregistrer ${t} dans la liste :\\n` +
    (names.length ? names.map((n,i) => `${i+1}. ${n}`).join('\\n') + '\\n' : '(aucune liste existante)\\n') +
    'Tapez un numéro ou un nouveau nom de liste :', names[0] || '');
  if(!choice) return;
  const name = /^\\d+$/.test(choice.trim()) ? names[+choice.trim() - 1] : choice.trim();
  if(!name) return;
  await fetch('/api/lists', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({action:'add', name, ticker: t})});
  fillMenus();
}
async function addRemote(t){
  const row = await (await fetch('/api/quote/'+encodeURIComponent(t))).json();
  if(!row.error && !DATA.some(d => d.ticker === row.ticker)) DATA.push(row);
  fetch('/api/history', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({q: document.getElementById('search').value, ticker: row.ticker || t})}).catch(()=>{});
  remoteResults = remoteResults.filter(r => r.ticker !== t);
  select(t);
}

async function select(t){
  selected = t; render();
  view = null;
  document.getElementById('side').style.display = 'block';
  const d = DATA.find(r => r.ticker === t);
  if(!d) return;
  document.getElementById('sideTitle').textContent = `${d.name} (${d.ticker}) — ${d.price.toFixed(2)} €`;
  document.getElementById('sideIsin').textContent = `ISIN ${d.isin}`;
  drawChart(await (await fetch('/api/intraday/'+t)).json());
  renderBook(await (await fetch('/api/orderbook/'+t)).json());
  clearInterval(bookTimer);
  bookTimer = setInterval(async () => {
    if(!selected) return;
    renderBook(await (await fetch('/api/orderbook/'+selected)).json());
  }, Math.max(1, CFG.book_refresh_s || 5) * 1000);
}

let lastPts = [], view = null, bookTimer = null;
function drawChart(pts){
  lastPts = pts;
  const svg = document.getElementById('chart');
  const w = 500, h = 150, pad = 8;
  if(!pts.length){ svg.innerHTML=''; return; }
  if(!view || view.i1 >= pts.length) view = {i0: 0, i1: pts.length - 1};
  const i0 = view.i0, i1 = Math.min(view.i1, pts.length - 1);
  const sub = pts.slice(i0, i1 + 1);
  const min = Math.min(...sub.map(p => p[3])), max = Math.max(...sub.map(p => p[2])), span = (max-min)||1;
  const step = (w - 2*pad) / Math.max(sub.length - 1, 1);
  const y = v => h - pad - (v-min)/span*(h-2*pad);
  const bw = Math.max(1.5, step * 0.7);
  let shapes = '';
  sub.forEach((p, i) => {
    const x = pad + i*step;
    const up = p[4] >= p[1];
    const col = up ? '#0a8f4a' : '#c62828';
    shapes += `<line x1="${x.toFixed(1)}" y1="${y(p[2]).toFixed(1)}" x2="${x.toFixed(1)}" y2="${y(p[3]).toFixed(1)}" stroke="${col}" stroke-width="1"/>` +
      `<rect x="${(x-bw/2).toFixed(1)}" y="${Math.min(y(p[1]),y(p[4])).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1,Math.abs(y(p[1])-y(p[4]))).toFixed(1)}" fill="${col}"/>`;
  });
  let ticks = '';
  const nt = Math.max(2, Math.min(6, sub.length));
  for(let t = 0; t < nt; t++){
    const idx = i0 + Math.round(t * (i1 - i0) / (nt - 1));
    const x = pad + (idx - i0) * step;
    ticks += `<line x1="${x.toFixed(1)}" y1="${h-pad}" x2="${x.toFixed(1)}" y2="${h-pad+4}" stroke="#999"/>` +
      `<text x="${Math.min(x + 2, w - 44).toFixed(1)}" y="${h - 1}" font-size="9" fill="#667">${pts[idx][0]}</text>`;
  }
  svg.innerHTML = shapes + ticks +
    `<line id="xh" x1="0" y1="${pad}" x2="0" y2="${h-pad}" stroke="#999" stroke-dasharray="3,3" visibility="hidden"/>` +
    `<text id="xl" font-size="10" fill="#333"></text>`;
  svg.onwheel = e => {
    e.preventDefault();
    const n = pts.length;
    const rect = svg.getBoundingClientRect();
    const x = (e.clientX - rect.left) * (w / rect.width);
    const anchor = i0 + (x - pad) / step;
    const delta = e.deltaY > 0 ? 1.25 : 0.8;
    const nn = Math.max(5, Math.min(n, (i1 - i0 + 1) * delta));
    const ni0 = Math.round(anchor - (anchor - i0) * (nn / (i1 - i0 + 1)));
    view.i0 = Math.max(0, Math.min(n - Math.round(nn), ni0));
    view.i1 = Math.min(n - 1, view.i0 + Math.round(nn) - 1);
    drawChart(pts);
  };
  let drag = null;
  svg.onpointerdown = e => {
    svg.setPointerCapture(e.pointerId);
    drag = {x: e.clientX, i0: view.i0, span: view.i1 - view.i0};
    e.preventDefault();
  };
  svg.onpointerup = () => { drag = null; };
  svg.onpointercancel = () => { drag = null; };
  svg.onpointermove = e => {
    const rect = svg.getBoundingClientRect();
    const x = (e.clientX - rect.left) * (w / rect.width);
    if(drag){
      const n = pts.length;
      const di = (e.clientX - drag.x) * (w / rect.width) / step;
      view.i0 = Math.max(0, Math.min(n - 1 - drag.span, Math.round(drag.i0 - di)));
      view.i1 = view.i0 + drag.span;
      drawChart(pts);
      return;
    }
    const idx = Math.max(i0, Math.min(i1, i0 + Math.round((x - pad) / step)));
    const px = pad + (idx - i0) * step;
    const py = y(pts[idx][4]);
    const xh = svg.querySelector('#xh'), xl = svg.querySelector('#xl');
    if(xh){ xh.setAttribute('x1', px); xh.setAttribute('x2', px); xh.setAttribute('visibility', 'visible'); }
    if(xl){ xl.setAttribute('x', Math.min(px + 4, w - 190)); xl.setAttribute('y', Math.max(py - 4, 10));
      xl.textContent = `${pts[idx][0]}  O:${pts[idx][1].toFixed(2)}  H:${pts[idx][2].toFixed(2)}  L:${pts[idx][3].toFixed(2)}  C:${pts[idx][4].toFixed(2)} €`; }
  };
  svg.onmouseleave = () => {
    drag = null;
    const xh = svg.querySelector('#xh'), xl = svg.querySelector('#xl');
    if(xh) xh.setAttribute('visibility', 'hidden');
    if(xl) xl.textContent = '';
  };
}

function renderBook(ob){
  for(const side of ['bids','asks']){
    const s = bookSort[side];
    const rows = [...ob[side]].sort((a,b) => (a[s.key]-b[s.key]) * s.dir);
    document.getElementById(side+'Body').innerHTML = rows.map(r =>
      `<tr><td>${r[0].toFixed(2)}</td><td>${r[1]}</td></tr>`).join('');
  }
  if(ob.asks.length && ob.bids.length)
    document.getElementById('spread').textContent = `Spread : ${(ob.asks[0][0]-ob.bids[0][0]).toFixed(2)} €`;
  if(ob.last_trade)
    document.getElementById('lastTrade').textContent =
      `Dernier match : ask=${ob.last_trade.ask.toFixed(2)} / bid=${ob.last_trade.bid.toFixed(2)} → transaction exécutée à ${ob.last_trade.price.toFixed(2)} € pour quantité=${ob.last_trade.qty}`;
  document.querySelectorAll('.bookCol th').forEach(th => {
    const side = th.dataset.side, key = +th.dataset.key, s = bookSort[side];
    th.textContent = th.textContent.replace(/ [▼▲]$/, '') + (s.key===key ? (s.dir>0?' ▲':' ▼') : '');
    th.onclick = () => {
      if(s.key === key) s.dir = -s.dir; else { s.key = key; s.dir = (key===0 ? -1 : 1); }
      fetch('/api/orderbook/'+selected).then(r=>r.json()).then(renderBook);
    };
  });
}

let beepCtx = null;
function beep(){
  if(!CFG.alarm_sound) return;
  beepCtx = beepCtx || new (window.AudioContext||window.webkitAudioContext)();
  const o = beepCtx.createOscillator(), g = beepCtx.createGain();
  o.type='sine'; o.frequency.value=880; o.connect(g); g.connect(beepCtx.destination);
  g.gain.setValueAtTime(0.15, beepCtx.currentTime);
  o.start(); o.stop(beepCtx.currentTime + 0.25);
}

async function fillMenus(){
  let l = null;
  try { l = await (await fetch('/api/lists')).json(); } catch(e){}
  if(!l || !l.markets) l = {markets: ['', 'CAC 40', 'SBF 120', 'CAC Small'], custom: {}, history: []};
  customLists = l.custom;
  historyTickers = l.history.map(e => e.ticker || e.q).filter(Boolean);
  const ms = document.getElementById('market');
  if(!ms.options.length){
    ms.innerHTML = l.markets.map(m => `<option value="${m}">${m || 'Tous les marchés Euronext'}</option>`).join('');
    ms.onchange = async () => {
      remoteResults = []; viewList = null;
      document.getElementById('lists').value = '';
      document.getElementById('search').value = '';
      await fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({...CFG, market: ms.value})});
      await fetch('/api/refresh', {method:'POST'});
      poll();
    };
  }
  if(CFG.market && [...ms.options].some(o => o.value === CFG.market)) ms.value = CFG.market;
  const ls = document.getElementById('lists');
  const cur = ls.value;
  ls.innerHTML = `<option value="">Liste : marché courant</option>` +
    `<option value="__history__">Historique des recherches</option>` +
    Object.keys(customLists).map(n => `<option value="${n}">${n}</option>`).join('');
  if(cur && [...ls.options].some(o => o.value === cur)) ls.value = cur;
  ls.onchange = async () => {
    viewList = ls.value || null;
    if(viewList === '__history__'){
      historyRows = historyTickers.length
        ? await (await fetch('/api/quotes?tickers='+encodeURIComponent(historyTickers.join(',')))).json() : [];
    } else if(viewList){
      const want = customLists[viewList] || [];
      const missing = want.filter(t => !DATA.some(d => d.ticker === t));
      if(missing.length){
        const rows = await (await fetch('/api/quotes?tickers='+encodeURIComponent(missing.join(',')))).json();
        rows.forEach(r => { if(!r.error && !DATA.some(d => d.ticker === r.ticker)) DATA.push(r); });
      }
    }
    render();
  };
}
document.getElementById('addList').onclick = async () => {
  const name = prompt('Nom de la nouvelle liste :');
  if(!name) return;
  const q = (document.getElementById('search').value||'').trim().toLowerCase();
  const tickers = DATA.filter(r => !q || matches(r, q)).map(r => r.ticker);
  await fetch('/api/lists', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({action:'create', name, tickers})});
  await fillMenus(); render();
};

async function poll(){
  const r = await (await fetch('/api/data')).json();
  CFG = r.config; DATA = r.rows;
  if(CFG.alarm_enabled && r.alerts.length && r.alerts.some(t => !prevAlerts.includes(t))) beep();
  prevAlerts = r.alerts;
  CFG.alerts = r.alerts;
  await fillMenus();
  buildHead(); render();
  document.getElementById('status').textContent =
    `Dernière analyse : ${r.last_update||'—'} • Prochaine : ${r.next_update||'hors horaires'} • Source : ${r.source}${r.error?' • ERREUR: '+r.error:''}`;
}

const modal = document.getElementById('modal');
document.getElementById('cfgBtn').onclick = () => {
  const c = CFG;
  c_interval.value = c.interval_min; c_start.value = c.start_time; c_end.value = c.end_time;
  c_days.value = c.days; c_depth.value = c.depth; c_book.value = c.book_refresh_s; c_thresh.value = c.alarm_threshold;
  document.querySelector(`input[name=al][value="${c.alarm_enabled?1:0}"]`).checked = true;
  document.querySelector(`input[name=sd][value="${c.alarm_sound?1:0}"]`).checked = true;
  modal.style.display = 'block';
};
document.getElementById('cancelCfg').onclick = () => modal.style.display = 'none';
document.getElementById('saveCfg').onclick = async () => {
  await fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({
    interval_min: +c_interval.value, start_time: c_start.value, end_time: c_end.value,
    days: Math.min(10, Math.max(1, +c_days.value)), depth: Math.min(50, Math.max(1, +c_depth.value)),
    book_refresh_s: Math.min(10, Math.max(1, +c_book.value)),
    alarm_threshold: +c_thresh.value,
    alarm_enabled: document.querySelector('input[name=al]:checked').value === '1',
    alarm_sound: document.querySelector('input[name=sd]:checked').value === '1',
  })});
  modal.style.display = 'none'; poll();
};

setInterval(poll, 5000);
document.getElementById('search').oninput = async () => {
  render();
  const q = (document.getElementById('search').value||'').trim();
  remoteResults = [];
  if(q.length >= 2){
    fetch('/api/history', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({q})}).catch(()=>{});
    if(!DATA.some(r => matches(r, q.toLowerCase()))){
      try { remoteResults = await (await fetch('/api/search/'+encodeURIComponent(q))).json(); } catch(e){}
    }
  }
  render();
};
poll();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return INDEX_HTML


@app.route("/api/data")
def api_data():
    with _lock:
        s = dict(_state)
    return jsonify({
        "rows": s["rows"], "alerts": s.get("alerts", []),
        "last_update": s.get("last_update"), "source": s.get("source"),
        "error": s.get("error"), "config": CFG,
        "next_update": (datetime.now() + timedelta(minutes=CFG["interval_min"])).strftime("%H:%M:%S")
                       if in_window() else None,
    })


@app.route("/api/intraday/<ticker>")
def api_intraday(ticker):
    return jsonify(fetch_intraday(ticker.upper()))


@app.route("/api/orderbook/<ticker>")
def api_orderbook(ticker):
    return jsonify(fetch_order_book(ticker.upper()))


@app.route("/api/search/<q>")
def api_search(q):
    return jsonify(search_market(q))


@app.route("/api/quote/<ticker>")
def api_quote(ticker):
    return jsonify(quote_one(ticker))


@app.route("/api/quotes")
def api_quotes():
    ts = request.args.get("tickers", "")
    return jsonify([quote_one(t) for t in ts.split(",") if t.strip()])


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    refresh()
    return jsonify({"ok": True})


@app.route("/api/lists")
def api_lists():
    l = load_lists()
    return jsonify({"markets": [""] + list(INDICES.keys()), "custom": l["custom"], "history": l["history"]})


@app.route("/api/lists", methods=["POST"])
def api_lists_post():
    d = request.get_json(force=True)
    l = load_lists()
    if d.get("action") == "create":
        name = str(d.get("name", "")).strip()
        if name:
            l["custom"][name] = d.get("tickers", [])
    elif d.get("action") == "delete":
        l["custom"].pop(d.get("name", ""), None)
    elif d.get("action") == "add":
        name = str(d.get("name", "")).strip()
        t = str(d.get("ticker", "")).strip().upper()
        if name and t:
            l["custom"].setdefault(name, [])
            if t not in l["custom"][name]:
                l["custom"][name].append(t)
    save_lists(l)
    return jsonify({"ok": True, "custom": l["custom"], "history": l["history"]})


@app.route("/api/history", methods=["POST"])
def api_history():
    d = request.get_json(force=True)
    l = load_lists()
    entry = {"q": str(d.get("q", "")), "ticker": str(d.get("ticker", ""))}
    l["history"] = [e for e in l["history"] if e.get("q") != entry["q"]][:49]
    l["history"].insert(0, entry)
    save_lists(l)
    return jsonify({"ok": True, "history": l["history"]})


@app.route("/api/config", methods=["POST"])
def api_config():
    global CFG
    d = request.get_json(force=True)
    CFG.update({
        "interval_min": max(1, int(d["interval_min"])),
        "start_time": d["start_time"], "end_time": d["end_time"],
        "days": min(10, max(1, int(d["days"]))),
        "depth": max(1, int(d["depth"])),
        "alarm_threshold": float(d["alarm_threshold"]),
        "alarm_enabled": bool(d["alarm_enabled"]),
        "alarm_sound": bool(d["alarm_sound"]),
        "market": d.get("market", CFG.get("market", "CAC 40")),
        "book_refresh_s": min(10, max(1, int(d.get("book_refresh_s", 5)))),
    })
    save_config(CFG)
    return jsonify({"ok": True, "config": CFG})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="données simulées hors ligne")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    DEMO = args.demo
    _state["source"] = "demo" if DEMO else "yahoo"
    threading.Thread(target=scheduler, daemon=True).start()
    refresh()
    webbrowser.open("http://127.0.0.1:%d" % args.port)
    app.run(host="127.0.0.1", port=args.port)
