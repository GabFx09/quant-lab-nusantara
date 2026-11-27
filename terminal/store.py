"""Jurnal trading & akun paper trading lokal (SQLite). Paper trading hanya simulasi — tidak ada order ke broker."""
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


def paper_state():
    with _lock, conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM paper_pos ORDER BY id")]
        out = []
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
                    _close(c, r, r["sl"] if hit_sl else r["tp"], "SL" if hit_sl else "TP")
                    continue
                r["price"], r["pnl"] = px, _pnl(r["symbol"], r["side"], r["lot"], r["entry"], px)
            out.append(r)
        hist = [dict(r) for r in c.execute("SELECT * FROM paper_hist ORDER BY closed")]
    realized = sum(h["pnl"] for h in hist)
    floating = sum(r.get("pnl") or 0 for r in out)
    return {"start": START_BALANCE, "balance": START_BALANCE + realized, "equity": START_BALANCE + realized + floating,
            "floating": floating, "positions": out, "history": hist[-200:],
            "stats": pnl_stats([h["pnl"] for h in hist])}
