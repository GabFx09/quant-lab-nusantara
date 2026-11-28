"""EMA 9/21 cross + filter EMA 200 + sesi London/NY, XAUUSD.

Sinyal di close bar i, eksekusi di open bar i+1 (sama dengan backtest.js).
- Cross berlawanan selalu menutup posisi.
- Entry baru hanya jika: sesi (07:00–20:00 UTC) dan searah EMA 200
  (BUY: close > EMA200, SELL: close < EMA200). Jika tidak lolos -> diam sampai cross berikutnya.
- tutup_sesi=True: posisi ditutup di open bar pertama setelah 20:00 UTC (tanpa swap).
PnL dalam USD per 0,01 lot (1 ons).
"""
import numpy as np
import pandas as pd

from . import engine as E
from .cycles import load
from .ema_sar import SWAP_LONG, ema, nights

SESI = (7, 20)


def run(bars, fast=9, slow=21, trend=200, spread_on=True, tutup_sesi=True, sesi=SESI, swap=True):
    o, c = bars.o.values, bars.c.values
    sp = bars.sp.values if spread_on else np.zeros(len(bars))
    f, s, tr = ema(c, fast), ema(c, slow), ema(c, trend) if trend else None
    n = len(c)
    sig = np.zeros(n, dtype=int)
    ok = np.arange(n) >= max(slow, trend or 0) - 1
    sig[1:][(f[:-1] <= s[:-1]) & (f[1:] > s[1:]) & ok[1:]] = 1
    sig[1:][(f[:-1] >= s[:-1]) & (f[1:] < s[1:]) & ok[1:]] = -1
    hour = bars.index.hour.values
    insesi = (hour >= sesi[0]) & (hour < sesi[1])
    t = bars.index
    rows = []
    pos, ein, iin = 0, 0.0, 0

    def close(j, why):
        nonlocal pos
        exitp = o[j] if pos > 0 else o[j] + sp[j]
        pnl = (exitp - ein) * pos
        sw = nights(t[iin], t[j]) * SWAP_LONG if (swap and pos > 0 and not tutup_sesi) else 0.0
        rows.append((t[iin], t[j], pos, ein, exitp, pnl, sw, pnl + sw, why))
        pos = 0

    for i in range(n - 1):
        j = i + 1
        if pos and tutup_sesi and not insesi[j]:
            close(j, "akhir sesi")
        g = sig[i]
        if not g:
            continue
        if pos and g == -pos:
            close(j, "cross")
        if pos == 0 and insesi[j] and (tr is None or (g > 0 and c[i] > tr[i]) or (g < 0 and c[i] < tr[i])):
            pos, iin = g, j
            ein = o[j] + sp[j] if g > 0 else o[j]
    return pd.DataFrame(rows, columns=["t_in", "t_out", "side", "entry", "exit", "pnl_price", "swap", "pnl", "why"])


def summary(tr):
    p = tr.pnl
    w, l = p[p > 0], p[p <= 0]
    eq = p.cumsum()
    return dict(n=len(tr), win=(p > 0).mean(), avg_win=w.mean(), avg_loss=l.mean(), pf=w.sum() / -l.sum(),
                total=p.sum(), maxdd=(eq - eq.cummax()).min(), t=p.mean() / p.std() * np.sqrt(len(p)),
                yrs_pos=int((p.groupby(tr.t_out.dt.year).sum() > 0).sum()), yrs=int(tr.t_out.dt.year.nunique()))


def main():
    m1 = load("m1")
    m1 = m1[m1.index >= "2017-05-01"]
    bars = E.to_m2(m1.reset_index(), 2)
    variants = [
        ("Tanpa filter (SAR murni)", dict(trend=None, sesi=(0, 24), tutup_sesi=False)),
        ("+ EMA 200", dict(trend=200, sesi=(0, 24), tutup_sesi=False)),
        ("+ Sesi London/NY", dict(trend=None)),
        ("+ EMA 200 + Sesi (tutup akhir sesi)", dict(trend=200)),
        ("+ EMA 200 + Sesi (tahan sampai cross)", dict(trend=200, tutup_sesi=False)),
    ]
    res = {}
    for spread_on in (False, True):
        print(f"\n===== XAUUSD M2 EMA 9/21, {bars.index[0].date()} .. {bars.index[-1].date()}, "
              f"{'DENGAN spread' if spread_on else 'TANPA spread (sesuai permintaan)'} =====")
        for name, kw in variants:
            tr = run(bars, spread_on=spread_on, **kw)
            s = summary(tr)
            res[(name, spread_on)] = tr
            print(f"{name:40s} trade {s['n']:6d}  win {s['win']:.1%}  untung ${s['avg_win']:.2f} rugi ${s['avg_loss']:.2f}  "
                  f"PF {s['pf']:.2f}  total ${s['total']:9,.0f}  maxDD ${s['maxdd']:8,.0f}  t {s['t']:+.2f}  tahun+ {s['yrs_pos']}/{s['yrs']}")
    for spread_on in (False, True):
        tr = res[("+ EMA 200 + Sesi (tutup akhir sesi)", spread_on)]
        y = tr.groupby(tr.t_out.dt.year).agg(trade=("pnl", "size"), total=("pnl", "sum"), win=("pnl", lambda x: (x > 0).mean()))
        print(f"\nPer tahun, EMA200 + sesi, {'dengan' if spread_on else 'tanpa'} spread:")
        print(y.round(2).T.to_string())
    pd.to_pickle(res, "data_cache/ema_filter.pkl")


if __name__ == "__main__":
    main()
