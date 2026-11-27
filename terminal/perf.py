"""Analisis performa trading pengguna dari riwayat deal MT5 (hanya membaca), Monte Carlo risiko,
dan kekuatan mata uang."""
import math
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import data
from .quant import f

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
WIB = 7   # server Exness = UTC


def _trades_from_deals(deals):
    pos = {}
    for d in deals:
        if d["type"] not in (0, 1) or not d["position"]:
            continue
        p = pos.setdefault(d["position"], {"in": None, "out": [], "cost": 0.0})
        p["cost"] += (d["commission"] or 0) + (d["swap"] or 0) + (d["fee"] or 0)
        (p["out"].append(d) if d["entry"] else p.__setitem__("in", d))
    out = []
    for pid, p in pos.items():
        if not p["in"] or not p["out"]:
            continue
        o = p["out"]
        gross = sum(x["profit"] for x in o)
        out.append({"id": pid, "symbol": p["in"]["symbol"], "side": "BUY" if p["in"]["type"] == 0 else "SELL",
                    "lot": p["in"]["lot"], "open_t": p["in"]["time"], "close_t": o[-1]["time"],
                    "open": p["in"]["price"], "close": sum(x["price"] * x["lot"] for x in o) / max(sum(x["lot"] for x in o), 1e-9),
                    "gross": gross, "cost": p["cost"], "pnl": gross + p["cost"]})
    out.sort(key=lambda t: t["close_t"])
    return out


def _grp(trades, keyf, order=None):
    g = defaultdict(list)
    for t in trades:
        g[keyf(t)].append(t["pnl"])
    keys = order if order else sorted(g, key=lambda k: -len(g[k]))
    rows = []
    for k in keys:
        if k not in g:
            continue
        p = np.array(g[k])
        w, l = p[p > 0], p[p <= 0]
        rows.append({"k": k, "n": len(p), "net": f(p.sum()), "winrate": f(len(w) / len(p)), "avg": f(p.mean()),
                     "pf": f(w.sum() / -l.sum()) if l.sum() < 0 else None})
    return rows


def _hold_bucket(sec):
    for lim, name in [(300, "< 5 mnt"), (1800, "5–30 mnt"), (7200, "30 mnt–2 jam"), (28800, "2–8 jam"), (86400, "8–24 jam")]:
        if sec < lim:
            return name
    return "> 1 hari"


def performance(days=365):
    acc = data.account(days)
    if not acc.get("connected"):
        raise ValueError("MT5 tidak tersambung")
    tr = _trades_from_deals(acc["deals"])
    if not tr:
        return {"n": 0}
    p = np.array([t["pnl"] for t in tr])
    w, l = p[p > 0], p[p <= 0]
    cum = np.cumsum(p)
    dd = cum - np.maximum.accumulate(np.r_[0, cum])[1:]
    # streak
    best = worst = cur = 0
    for x in p:
        if x > 0:
            cur = cur + 1 if cur > 0 else 1
        else:
            cur = cur - 1 if cur < 0 else -1
        best, worst = max(best, cur), min(worst, cur)
    # balas dendam: trade dibuka ≤ 15 menit setelah trade rugi ditutup
    import bisect
    closes = [t["close_t"] for t in tr]          # tr sudah urut waktu tutup
    rev, norm = [], []
    for t in tr:
        j = bisect.bisect_right(closes, t["open_t"]) - 1
        last = tr[j] if j >= 0 else None
        if last and last["id"] != t["id"] and last["pnl"] < 0 and t["open_t"] - last["close_t"] <= 900:
            rev.append(t["pnl"])
        else:
            norm.append(t["pnl"])
    # overtrading per hari
    per_day = defaultdict(list)
    for t in tr:
        per_day[datetime.fromtimestamp(t["open_t"] + WIB * 3600, timezone.utc).date()].append(t["pnl"])
    day_rows = defaultdict(list)
    for d, v in per_day.items():
        n = len(v)
        day_rows["1–3 trade" if n <= 3 else "4–10 trade" if n <= 10 else "> 10 trade"].append(sum(v))
    overtrade = [{"k": k, "days": len(v), "net": f(sum(v)), "avg_day": f(np.mean(v)),
                  "green_days": f(np.mean(np.array(v) > 0))} for k, v in
                 ((k, day_rows[k]) for k in ["1–3 trade", "4–10 trade", "> 10 trade"]) if v]
    hours = lambda t: datetime.fromtimestamp(t["open_t"] + WIB * 3600, timezone.utc).hour
    wd = lambda t: HARI[datetime.fromtimestamp(t["open_t"] + WIB * 3600, timezone.utc).weekday()]
    lots = sorted({t["lot"] for t in tr})
    summary = {"n": len(p), "net": f(p.sum()), "gross": f(sum(t["gross"] for t in tr)), "costs": f(sum(t["cost"] for t in tr)),
               "winrate": f(len(w) / len(p)), "avg_win": f(w.mean()) if len(w) else None, "avg_loss": f(l.mean()) if len(l) else None,
               "pf": f(w.sum() / -l.sum()) if l.sum() < 0 else None, "expectancy": f(p.mean()),
               "payoff": f(w.mean() / -l.mean()) if len(w) and len(l) and l.mean() < 0 else None,
               "max_dd": f(dd.min()), "best": f(p.max()), "worst": f(p.min()), "win_streak": best, "loss_streak": -worst,
               "t": f(p.mean() / p.std() * math.sqrt(len(p))) if p.std() > 0 else None,
               "from": tr[0]["open_t"], "to": tr[-1]["close_t"], "trading_days": len(per_day),
               "avg_hold_min": f(np.mean([(t["close_t"] - t["open_t"]) / 60 for t in tr]))}
    holds = ["< 5 mnt", "5–30 mnt", "30 mnt–2 jam", "2–8 jam", "8–24 jam", "> 1 hari"]
    out = {"summary": summary,
           "by_symbol": _grp(tr, lambda t: t["symbol"]), "by_side": _grp(tr, lambda t: t["side"]),
           "by_hour": _grp(tr, hours, list(range(24))), "by_weekday": _grp(tr, wd, HARI),
           "by_hold": _grp(tr, lambda t: _hold_bucket(t["close_t"] - t["open_t"]), holds),
           "by_lot": _grp(tr, lambda t: f"{t['lot']:.2f}", [f"{x:.2f}" for x in lots]),
           "revenge": {"n": len(rev), "net": f(sum(rev)), "avg": f(np.mean(rev)) if rev else None,
                       "winrate": f(np.mean(np.array(rev) > 0)) if rev else None,
                       "n_other": len(norm), "avg_other": f(np.mean(norm)) if norm else None},
           "overtrade": overtrade,
           "curve": [[t["close_t"], f(c)] for t, c in zip(tr, cum)],
           "trades": tr[-300:]}
    out["leaks"] = _leaks(out)
    return out


def _leaks(o):
    """Temukan kebocoran terbesar: kelompok dengan rugi bersih terbesar (minimal 10 trade)."""
    found = []
    for name, key in [("Simbol", "by_symbol"), ("Arah", "by_side"), ("Jam masuk (WIB)", "by_hour"), ("Hari", "by_weekday"),
                      ("Lama posisi", "by_hold"), ("Ukuran lot", "by_lot")]:
        for r in o[key]:
            if r["n"] >= 10 and (r["net"] or 0) < 0:
                found.append({"group": name, "k": f"{r['k']:02d}:00" if key == "by_hour" else str(r["k"]), "n": r["n"], "net": r["net"],
                              "winrate": r["winrate"]})
    rv = o["revenge"]
    if rv["n"] >= 10 and (rv["net"] or 0) < 0:
        found.append({"group": "Perilaku", "k": "masuk ≤15 mnt setelah rugi", "n": rv["n"], "net": rv["net"], "winrate": rv["winrate"]})
    found.sort(key=lambda x: x["net"])
    return found[:8]


# ------------------------------------------------------------------ Monte Carlo
def montecarlo(winrate, rr, risk_pct, n_trades=200, n_sims=5000, start=1000.0, ruin_pct=50.0, seed=None, compounding=True):
    """Simulasi urutan trade acak. Rugi = -risk, menang = +risk*rr (dalam % saldo)."""
    if not (0 < winrate < 1) or rr <= 0 or not (0 < risk_pct < 100):
        raise ValueError("Parameter tidak valid")
    n_trades, n_sims = int(min(n_trades, 2000)), int(min(n_sims, 20000))
    rng = np.random.default_rng(seed)
    wins = rng.random((n_sims, n_trades)) < winrate
    r = np.where(wins, risk_pct / 100 * rr, -risk_pct / 100)
    if compounding:
        eq = start * np.cumprod(1 + r, axis=1)
    else:
        eq = start + np.cumsum(r * start, axis=1)
    eq = np.concatenate([np.full((n_sims, 1), start), eq], axis=1)
    peak = np.maximum.accumulate(eq, axis=1)
    mdd = ((eq / peak) - 1).min(axis=1)
    final = eq[:, -1]
    ruined = (eq.min(axis=1) <= start * (1 - ruin_pct / 100)).mean()
    # streak rugi terpanjang
    ls = np.zeros(n_sims, int)
    cur = np.zeros(n_sims, int)
    for j in range(n_trades):
        cur = np.where(~wins[:, j], cur + 1, 0)
        ls = np.maximum(ls, cur)
    pc = lambda a, q: f(np.percentile(a, q))
    paths = [[f(x) for x in eq[i, ::max(1, n_trades // 200)]] for i in range(min(40, n_sims))]
    bands = {q: [f(x) for x in np.percentile(eq, q, axis=0)[::max(1, n_trades // 200)]] for q in (5, 25, 50, 75, 95)}
    exp_r = winrate * rr - (1 - winrate)
    return {"expectancy_r": f(exp_r), "breakeven_winrate": f(1 / (1 + rr)),
            "final": {"p5": pc(final, 5), "p25": pc(final, 25), "p50": pc(final, 50), "p75": pc(final, 75), "p95": pc(final, 95)},
            "maxdd": {"p50": pc(mdd, 50), "p95": pc(mdd, 5), "worst": f(mdd.min())},
            "loss_streak": {"p50": int(np.percentile(ls, 50)), "p95": int(np.percentile(ls, 95)), "max": int(ls.max())},
            "prob_profit": f((final > start).mean()), "prob_ruin": f(ruined), "ruin_pct": ruin_pct,
            "paths": paths, "bands": {str(k): v for k, v in bands.items()}, "start": start, "n_trades": n_trades}


# ------------------------------------------------------------------ kekuatan mata uang
CCY = ["USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"]


def currency_strength(tf="D1"):
    def load():
        pairs = [a + b for i, a in enumerate(CCY) for b in CCY[i + 1:]]
        chg = {}
        for p in pairs:
            for sym, inv in ((p, False), (p[3:] + p[:3], True)):
                d = data._mt5_rates(sym, tf, 30)
                if d is None:
                    continue
                c = d.close
                chg[sym] = {"inv": inv, "base": sym[:3], "quote": sym[3:],
                            "1": (c.iloc[-1] / c.iloc[-2] - 1) * 100, "5": (c.iloc[-1] / c.iloc[-6] - 1) * 100,
                            "20": (c.iloc[-1] / c.iloc[-21] - 1) * 100}
                break
        out = {}
        for per in ("1", "5", "20"):
            s, n = defaultdict(float), defaultdict(int)
            for v in chg.values():
                s[v["base"]] += v[per]
                s[v["quote"]] -= v[per]
                n[v["base"]] += 1
                n[v["quote"]] += 1
            out[per] = {c: f(s[c] / n[c]) if n[c] else None for c in CCY}
        return {"tf": tf, "pairs": len(chg), "strength": out,
                "matrix": {k: {"1": f(v["1"]), "5": f(v["5"])} for k, v in chg.items()}}
    return data.cached(("cs", tf), 60, load)
