"""Jurnal trading & akun paper trading lokal (SQLite). Paper trading hanya simulasi — tidak ada order ke broker."""
import json
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

from . import data
from .quant import f

DB = Path(__file__).resolve().parent.parent / "data_cache" / "terminal.db"
_lock = threading.Lock()


def conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, date TEXT, symbol TEXT, side TEXT, lot REAL,
        entry REAL, exit REAL, sl REAL, tp REAL, pnl REAL, setup TEXT, notes TEXT, created INTEGER);
    CREATE TABLE IF NOT EXISTS paper_pos(id INTEGER PRIMARY KEY, symbol TEXT, side INTEGER, lot REAL,
        entry REAL, sl REAL, tp REAL, opened INTEGER, note TEXT);
    CREATE TABLE IF NOT EXISTS paper_hist(id INTEGER PRIMARY KEY, symbol TEXT, side INTEGER, lot REAL,
        entry REAL, exit REAL, pnl REAL, opened INTEGER, closed INTEGER, reason TEXT);
    CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
    """)
    return c


# ------------------------------------------------------------------ jurnal
JCOLS = ["date", "symbol", "side", "lot", "entry", "exit", "sl", "tp", "pnl", "setup", "notes"]


def journal_add(e):
    vals = [e.get(k) for k in JCOLS]
    with _lock, conn() as c:
        c.execute(f"INSERT INTO journal({','.join(JCOLS)},created) VALUES({','.join('?' * len(JCOLS))},?)",
                  vals + [int(time.time())])


def journal_delete(i):
    with _lock, conn() as c:
        c.execute("DELETE FROM journal WHERE id=?", (int(i),))


def journal_list():
    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM journal ORDER BY date, id")]
    return {"rows": rows, "stats": pnl_stats([r["pnl"] or 0 for r in rows]),
            "by_setup": _group(rows, "setup"), "by_symbol": _group(rows, "symbol")}


def _group(rows, key):
    g = {}
    for r in rows:
        g.setdefault(r[key] or "-", []).append(r["pnl"] or 0)
    return {k: pnl_stats(v) for k, v in g.items()}


def pnl_stats(p):
    p = np.array(p, dtype=float)
    if not len(p):
        return {"n": 0}
    w, l = p[p > 0], p[p <= 0]
    cum = np.cumsum(p)
    return {"n": len(p), "net": f(p.sum()), "winrate": f(len(w) / len(p)), "avg_win": f(w.mean()) if len(w) else None,
            "avg_loss": f(l.mean()) if len(l) else None, "pf": f(w.sum() / -l.sum()) if l.sum() < 0 else None,
            "expectancy": f(p.mean()), "max_dd": f((cum - np.maximum.accumulate(np.r_[0, cum])[1:]).min()),
            "t": f(p.mean() / p.std() * np.sqrt(len(p))) if len(p) > 2 and p.std() > 0 else None,
            "curve": [f(x) for x in cum]}


# ------------------------------------------------------------------ gambar di grafik
def drawings_get(symbol):
    v, pip = kv_get("draw:" + symbol), kv_get("pip:" + symbol)
    return {"items": json.loads(v) if v else None, "pip": float(pip) if pip else None}


def drawings_set(symbol, items, pip=None):
    if not isinstance(items, list) or len(items) > 1000 or not all(isinstance(x, dict) for x in items):
        raise ValueError("Daftar gambar tidak valid")
    if pip is not None:
        pip = float(pip)
        if not 0 < pip < 1e6:
            raise ValueError("Ukuran pip tidak valid")
        kv_set("pip:" + symbol, repr(pip))
    kv_set("draw:" + symbol, json.dumps(items))
    return {"n": len(items)}


# ------------------------------------------------------------------ paper trading
START_BALANCE = 10000.0


def _pnl(sym, side, lot, entry, px):
    sp = data.spec(sym)
    return (px - entry) * side / sp["tick_size"] * sp["tick_value"] * lot


def paper_open(sym, side, lot, sl=None, tp=None, note=""):
    side = 1 if int(side) > 0 else -1
    lot = float(lot)
    if not 0 < lot <= 100:
        raise ValueError("Lot tidak valid")
    q = data.quote(sym)
    px = q["ask"] if side > 0 else q["bid"]
    with _lock, conn() as c:
        c.execute("INSERT INTO paper_pos(symbol,side,lot,entry,sl,tp,opened,note) VALUES(?,?,?,?,?,?,?,?)",
                  (sym, side, lot, px, sl, tp, int(time.time()), note))


def _close(c, row, px, reason):
    pnl = _pnl(row["symbol"], row["side"], row["lot"], row["entry"], px)
    c.execute("INSERT INTO paper_hist(symbol,side,lot,entry,exit,pnl,opened,closed,reason) VALUES(?,?,?,?,?,?,?,?,?)",
              (row["symbol"], row["side"], row["lot"], row["entry"], px, pnl, row["opened"], int(time.time()), reason))
    c.execute("DELETE FROM paper_pos WHERE id=?", (row["id"],))


def paper_close(i):
    with _lock, conn() as c:
        row = c.execute("SELECT * FROM paper_pos WHERE id=?", (int(i),)).fetchone()
        if row:
            q = data.quote(row["symbol"])
            _close(c, row, q["bid"] if row["side"] > 0 else q["ask"], "manual")


def paper_reset():
    with _lock, conn() as c:
        c.execute("DELETE FROM paper_pos")
        c.execute("DELETE FROM paper_hist")


def _tell(kind, texts):
    """Teruskan ke Telegram (bila disetel). Dipanggil di luar _lock."""
    if texts:
        from . import notify
        for t in texts:
            notify.push(kind, t)


def paper_state():
    with _lock, conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM paper_pos ORDER BY id")]
        out, done = [], []
        for r in rows:
            try:
                q = data.quote(r["symbol"])
            except Exception:
                q = None
            if q:
                px = q["bid"] if r["side"] > 0 else q["ask"]
                hit_sl = r["sl"] and ((r["side"] > 0 and px <= r["sl"]) or (r["side"] < 0 and px >= r["sl"]))
                hit_tp = r["tp"] and ((r["side"] > 0 and px >= r["tp"]) or (r["side"] < 0 and px <= r["tp"]))
                if hit_sl or hit_tp:
                    xp, why = (r["sl"], "SL") if hit_sl else (r["tp"], "TP")
                    _close(c, r, xp, why)
                    done.append(f"📝 Paper {why}: {'BUY' if r['side'] > 0 else 'SELL'} {r['symbol']} {r['lot']:g} lot, "
                                f"{r['entry']:g} → {xp:g}\nHasil {_pnl(r['symbol'], r['side'], r['lot'], r['entry'], xp):+.2f} USD (simulasi)")
                    continue
                r["price"], r["pnl"] = px, _pnl(r["symbol"], r["side"], r["lot"], r["entry"], px)
            out.append(r)
        hist = [dict(r) for r in c.execute("SELECT * FROM paper_hist ORDER BY closed")]
    _tell("paper", done)
    realized = sum(h["pnl"] for h in hist)
    floating = sum(r.get("pnl") or 0 for r in out)
    return {"start": START_BALANCE, "balance": START_BALANCE + realized, "equity": START_BALANCE + realized + floating,
            "floating": floating, "positions": out, "history": hist[-200:],
            "stats": pnl_stats([h["pnl"] for h in hist])}


# ------------------------------------------------------------------ impor jurnal dari riwayat MT5 (hanya baca)
def journal_import_mt5(days=365):
    from datetime import datetime, timezone
    acc = data.account(days)
    if not acc.get("connected"):
        raise ValueError("MT5 tidak tersambung")
    pos = {}
    for d in acc["deals"]:
        if d["type"] not in (0, 1) or not d["position"]:
            continue                      # lewati deposit/penarikan/bonus
        p = pos.setdefault(d["position"], {"in": None, "out": [], "cost": 0.0})
        p["cost"] += (d["commission"] or 0) + (d["swap"] or 0) + (d["fee"] or 0)
        if d["entry"] == 0:
            p["in"] = d
        else:
            p["out"].append(d)
    with conn() as c:
        have = {r[0] for r in c.execute("SELECT notes FROM journal WHERE notes LIKE 'MT5 pos #%'")}
    added = 0
    for pid, p in pos.items():
        tag = f"MT5 pos #{pid}"
        if not p["in"] or not p["out"] or tag in have:
            continue
        o = p["out"]
        lot = sum(x["lot"] for x in o)
        exit_px = sum(x["price"] * x["lot"] for x in o) / lot if lot else None
        pnl = sum(x["profit"] for x in o) + p["cost"]
        journal_add({"date": datetime.fromtimestamp(o[-1]["time"], timezone.utc).strftime("%Y-%m-%d"),
                     "symbol": p["in"]["symbol"], "side": "BUY" if p["in"]["type"] == 0 else "SELL",
                     "lot": p["in"]["lot"], "entry": p["in"]["price"], "exit": exit_px, "pnl": round(pnl, 2),
                     "setup": "MT5", "notes": tag})
        added += 1
    out = journal_list()
    out["imported"] = added
    return out


# ------------------------------------------------------------------ alert harga & sinyal
def _alerts_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, symbol TEXT, kind TEXT, level REAL,
                 tf TEXT, note TEXT, created INTEGER, fired INTEGER, fired_px REAL, last_pos INTEGER)""")


def alert_add(symbol, kind, level=None, tf="H4", note=""):
    if kind not in ("above", "below", "signal"):
        raise ValueError("Jenis alert tidak valid")
    if kind != "signal" and level is None:
        raise ValueError("Isi level harga")
    with _lock, conn() as c:
        _alerts_table(c)
        c.execute("INSERT INTO alerts(symbol,kind,level,tf,note,created) VALUES(?,?,?,?,?,?)",
                  (symbol, kind, level, tf, note[:120], int(time.time())))


def alert_delete(i):
    with _lock, conn() as c:
        _alerts_table(c)
        c.execute("DELETE FROM alerts WHERE id=?", (int(i),))


_fired = []


def alerts_check():
    from . import quant
    fired = []
    with _lock, conn() as c:
        _alerts_table(c)
        rows = [dict(r) for r in c.execute("SELECT * FROM alerts ORDER BY id")]
        for a in rows:
            if a["fired"]:
                continue
            try:
                if a["kind"] == "signal":
                    pos = data.cached(("alertsig", a["symbol"], a["tf"]), 20, lambda: int(
                        quant.pos_ema_cross(data.rates(a["symbol"], a["tf"], 600)[0].iloc[:-1])[-1]))   # candle selesai saja
                    a["current"] = pos
                    if a["last_pos"] is None:
                        c.execute("UPDATE alerts SET last_pos=? WHERE id=?", (pos, a["id"]))
                    elif pos != a["last_pos"]:
                        msg = {1: "LONG", -1: "SHORT", 0: "flat/exit"}[pos]
                        c.execute("UPDATE alerts SET last_pos=? WHERE id=?", (pos, a["id"]))
                        fired.append({"id": a["id"], "text": f"{a['symbol']} {a['tf']}: sinyal EMA berubah menjadi {msg}",
                                      "time": int(time.time())})
                else:
                    q = data.quote(a["symbol"])
                    px = q["bid"]
                    a["current"] = px
                    if (a["kind"] == "above" and px >= a["level"]) or (a["kind"] == "below" and px <= a["level"]):
                        c.execute("UPDATE alerts SET fired=?, fired_px=? WHERE id=?", (int(time.time()), px, a["id"]))
                        a["fired"], a["fired_px"] = int(time.time()), px
                        word = "naik ke atas" if a["kind"] == "above" else "turun ke bawah"
                        fired.append({"id": a["id"], "text": f"{a['symbol']} {word} {a['level']} (harga {px})",
                                      "time": int(time.time())})
            except Exception as e:
                a["error"] = str(e)
    _tell("alert", ["⏰ ALERT " + x["text"] for x in fired])
    # pemeriksaan bisa dipicu server maupun browser: simpan sebentar supaya browser tetap menerima
    now = int(time.time())
    _fired[:] = [x for x in _fired if now - x["time"] < 60] + fired
    return {"alerts": rows, "fired": list(_fired)}


def kv_get(k):
    with conn() as c:
        r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else None


def kv_set(k, v):
    with _lock, conn() as c:
        c.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
