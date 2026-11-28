"""Simulasi akun kecil ($100) untuk 3 varian EA QuantLab_EMA_H1.

Mode A: lot tetap 0,01 tanpa SL (persis EA sekarang). Akun dianggap habis (stop out) jika
        saldo + floating loss terburuk dalam bar <= 0.
Mode B: risiko R% saldo per trade, SL = k x ATR(14) H1; lot = floor(R% saldo / (SL x 100), 0.01).
        Trade dilewati jika lot < 0,01. SL dicek intrabar (bid/ask), gap -> keluar di open.
Sinyal & filter sama dengan scalp/obv_tv.py (EMA 9/21 cross, EMA200, OBV TV, sesi 07–20 UTC).
"""
import numpy as np
import pandas as pd

from . import engine as E
from .cycles import load
from .ema_sar import SWAP_LONG, ema, nights
from .obv_tv import flips, obv_tv

CONTRACT = 100          # 1 lot = 100 ons


def atr(bars, n=14):
    pc = bars.c.shift()
    tr = pd.concat([bars.h - bars.l, (bars.h - pc).abs(), (bars.l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean().values


def setup(bars):
    c = bars.c.values
    f, s, t200 = ema(c, 9), ema(c, 21), ema(c, 200)
    sig = flips(np.where(f > s, 1, np.where(f < s, -1, 0)))
    sig[:200] = 0
    _, oc = obv_tv(bars)
    hour = bars.index.hour.values
    trend = lambda i, g: (g > 0 and c[i] > t200[i]) or (g < 0 and c[i] < t200[i])
    allow = {
        1: lambda i, g: trend(i, g) and oc[i] == g,
        2: lambda i, g: trend(i, g) and 7 <= hour[i + 1] < 20,
        3: lambda i, g: trend(i, g),
    }
    return sig, allow


def simulate(bars, sig, allow, start_bal=100.0, risk=None, k_atr=2.0, fixed_lot=0.01, start=None):
    o, h, l, c, sp = bars.o.values, bars.h.values, bars.l.values, bars.c.values, bars.sp.values
    a = atr(bars)
    t = bars.index
    i0 = 0 if start is None else int(np.searchsorted(t, pd.Timestamp(start)))
    bal, peak, maxdd = start_bal, start_bal, 0.0
    pos = None          # dict side, entry, lot, stop, i_in
    trades, skipped, blown_at = [], 0, None
    curve = []

    def close(j, px, why):
        nonlocal bal, pos
        pnl = (px - pos["entry"]) * pos["side"] * pos["lot"] * CONTRACT
        if pos["side"] > 0:
            pnl += nights(t[pos["i"]], t[j]) * SWAP_LONG * pos["lot"] * CONTRACT
        bal += pnl
        trades.append((t[pos["i"]], t[j], pos["side"], pos["lot"], pnl, why, bal))
        pos = None

    for i in range(i0, len(o) - 1):
        j = i + 1
        # --- cek bar j untuk posisi terbuka (SL & floating loss)
        if pos is not None:
            sd = pos["side"]
            worst = l[j] if sd > 0 else h[j] + sp[j]
            if pos["stop"] is not None:
                if sd > 0 and l[j] <= pos["stop"]:
                    close(j, min(o[j], pos["stop"]), "SL")
                elif sd < 0 and h[j] + sp[j] >= pos["stop"]:
                    close(j, max(o[j] + sp[j], pos["stop"]), "SL")
            if pos is not None:
                floating = (worst - pos["entry"]) * sd * pos["lot"] * CONTRACT
                if bal + floating <= 0:
                    close(j, worst, "STOP OUT")
                    blown_at = t[j]
                    break
        g = sig[i]
        if g:
            if pos is not None and g == -pos["side"]:
                close(j, o[j] if pos["side"] > 0 else o[j] + sp[j], "cross")
            if pos is None and allow(i, g):
                entry = o[j] + sp[j] if g > 0 else o[j]
                if risk is None:
                    lot, stop = fixed_lot, None
                else:
                    sl = k_atr * a[i]
                    lot = np.floor(bal * risk / (sl * CONTRACT) / 0.01 + 1e-9) * 0.01
                    stop = entry - g * sl
                if lot < 0.01 - 1e-9:
                    skipped += 1
                else:
                    pos = dict(side=g, entry=entry, lot=round(lot, 2), stop=stop, i=j)
        if bal <= 0:
            blown_at = t[j]
            break
        peak = max(peak, bal)
        maxdd = min(maxdd, bal / peak - 1)
        curve.append((t[j], bal))
    tr = pd.DataFrame(trades, columns=["t_in", "t_out", "side", "lot", "pnl", "why", "bal"])
    return dict(trades=tr, final=bal, maxdd=maxdd, skipped=skipped, blown=blown_at,
                curve=pd.Series(dict(curve)) if curve else pd.Series(dtype=float))


def main():
    m1 = load("m1")
    m1 = m1[m1.index >= "2017-05-01"]
    bars = E.to_m2(m1.reset_index(), 60)
    sig, allow = setup(bars)
    nama = {1: "EMA+EMA200+OBV TV", 2: "EMA+EMA200+sesi", 3: "EMA+EMA200"}
    for start in ("2017-05-01", "2023-01-01", "2025-01-01"):
        print(f"\n===== Modal $100 mulai {start} s/d 2026-11-13 =====")
        for v in (1, 2, 3):
            for label, kw in (("Lot 0,01 tanpa SL", dict(risk=None)),
                              ("Risiko 10%, SL 2xATR", dict(risk=0.10, k_atr=2.0))):
                r = simulate(bars, sig, allow[v], 100.0, start=start, **kw)
                tr = r["trades"]
                n = len(tr)
                win = (tr.pnl > 0).mean() if n else float("nan")
                blown = f"HABIS {r['blown'].date()}" if r["blown"] is not None else "bertahan"
                low = tr.bal.min() if n else 100
                print(f"V{v} {nama[v]:18s} | {label:20s} | trade {n:4d} lewati {r['skipped']:4d} win {win:5.1%} "
                      f"| saldo akhir ${r['final']:9,.2f} | saldo terendah ${low:8,.2f} | maxDD {r['maxdd']:6.1%} | {blown}")


if __name__ == "__main__":
    main()
