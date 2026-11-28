"""Backtest EMA cross stop-and-reverse, persis seperti terminal Parapat FX (backtest.js).

Aturan:
- EMA standar: k = 2/(n+1), diawali harga pertama (sama dengan ema() di backtest.js).
- Sinyal di penutupan bar i: fast[i-1] <= slow[i-1] dan fast[i] > slow[i] -> BUY; kebalikannya -> SELL.
- Eksekusi di OPEN bar i+1: posisi lama ditutup dan posisi baru dibuka di harga yang sama.
  BUY masuk di ask (bid + spread) dan keluar di bid; SELL masuk di bid dan keluar di ask.
- Tanpa SL/TP: posisi selalu ada di pasar, hanya berbalik saat cross.
- Swap: long dikenai swap akun (-471,7 poin = -$0,4717/ons per malam, Rabu 3x); short 0.
- PnL dalam USD per 0,01 lot (1 ons).
"""
import sys

import numpy as np
import pandas as pd

from . import engine as E
from .cycles import load

SWAP_LONG = -0.4717     # USD per ons per malam (dari symbol_info akun)
SWAP_SHORT = 0.0
ROLL_HOUR = 21          # jam rollover UTC (server Exness)


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values


def nights(t0, t1):
    """Jumlah malam swap antara dua waktu (Rabu dihitung 3x)."""
    d0 = (t0 - pd.Timedelta(hours=ROLL_HOUR)).normalize()
    d1 = (t1 - pd.Timedelta(hours=ROLL_HOUR)).normalize()
    days = pd.date_range(d0 + pd.Timedelta(days=1), d1, freq="D")
    days = days[days.weekday < 5]
    return int(len(days) + 2 * (days.weekday == 2).sum())


def run(bars, fast=9, slow=21, slip=0.0, swap=True, spread_scale=1.0):
    o, c = bars.o.values, bars.c.values
    sp = bars.sp.values * spread_scale
    f, s = ema(c, fast), ema(c, slow)
    valid = np.arange(len(c)) >= slow - 1                     # sama dengan "belum sah" di backtest.js
    up = (f[:-1] <= s[:-1]) & (f[1:] > s[1:]) & valid[1:]
    dn = (f[:-1] >= s[:-1]) & (f[1:] < s[1:]) & valid[1:]
    sig_i = np.where(up | dn)[0] + 1                         # bar tempat cross terkonfirmasi
    side = np.where(up[sig_i - 1], 1, -1)
    ex = sig_i + 1                                           # eksekusi di open bar berikutnya
    keep = ex < len(o)
    sig_i, side, ex = sig_i[keep], side[keep], ex[keep]
    t = bars.index
    rows = []
    for j in range(len(ex) - 1):
        a, b, sd = ex[j], ex[j + 1], side[j]
        if sd > 0:
            entry, exitp = o[a] + sp[a] + slip, o[b] - slip
        else:
            entry, exitp = o[a] - slip, o[b] + sp[b] + slip
        pnl = (exitp - entry) * sd
        n = nights(t[a], t[b]) if swap else 0
        sw = n * (SWAP_LONG if sd > 0 else SWAP_SHORT)
        rows.append((t[a], t[b], sd, entry, exitp, pnl, sw, pnl + sw, b - a, n))
    tr = pd.DataFrame(rows, columns=["t_in", "t_out", "side", "entry", "exit", "pnl_price", "swap", "pnl", "bars", "nights"])
    return tr


def stats(tr, label=""):
    p = tr.pnl
    w, l = p[p > 0], p[p <= 0]
    eq = p.cumsum()
    yrs = (tr.t_out.iloc[-1] - tr.t_in.iloc[0]).days / 365.25
    return dict(label=label, trades=len(tr), per_hari=len(tr) / (yrs * 260), win=(p > 0).mean(),
                avg_win=w.mean(), avg_loss=l.mean(), exp=p.mean(), pf=w.sum() / -l.sum(), total=p.sum(),
                swap=tr.swap.sum(), biaya_spread=None, maxdd=(eq - eq.cummax()).min(),
                t=p.mean() / p.std() * np.sqrt(len(p)), hold_min=tr.bars.mean())


def main():
    m1 = load("m1")
    m1 = m1[m1.index >= "2017-05-01"]
    out = {}
    for tf in (int(a) for a in (sys.argv[1:] or ["2"])):
        bars = E.to_m2(m1.reset_index(), tf)
        tr = run(bars)
        out[tf] = (bars, tr)
        s = stats(tr)
        print(f"\n=== EMA 9/21 stop-and-reverse, XAUUSD M{tf}, {bars.index[0].date()} .. {bars.index[-1].date()}")
        print(f"trade {s['trades']} (~{s['per_hari']:.1f}/hari), winrate {s['win']:.1%}, rata2 untung ${s['avg_win']:.2f}, "
              f"rata2 rugi ${s['avg_loss']:.2f}, PF {s['pf']:.2f}, total ${s['total']:,.0f} per 0,01 lot "
              f"(swap ${s['swap']:,.0f}), maxDD ${s['maxdd']:,.0f}, t {s['t']:.2f}, lama posisi {s['hold_min'] * tf:.0f} menit")
        gross = tr.pnl_price + tr.side.map({1: 0, -1: 0})
        cost = (bars.sp.values[np.searchsorted(bars.index, tr.t_in)]).sum()
        print(f"  tanpa biaya (spread dikembalikan, tanpa swap): ${(tr.pnl_price.sum() + cost):,.0f}  | spread dibayar ${cost:,.0f}")
        y = tr.groupby(tr.t_out.dt.year).agg(n=("pnl", "size"), total=("pnl", "sum"), win=("pnl", lambda x: (x > 0).mean()))
        print(y.round(2).to_string())
        del gross
    pd.to_pickle(out, "data_cache/ema_sar.pkl")
    return out


if __name__ == "__main__":
    main()
