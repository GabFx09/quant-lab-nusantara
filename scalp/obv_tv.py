"""OBV TV (OBV MACD Indicator, RafaelZioni) — port 1:1 dari obvTvSeq() di terminal.js,
plus backtest strategi EMA / OBV TV di M30 & H1 untuk XAUUSD.

Semua strategi: sinyal di close bar i, eksekusi di open bar i+1, stop-and-reverse
(posisi ditahan sampai sinyal berlawanan), BUY di ask / SELL di bid, spread per bar
(min $0,168) dan swap long akun. PnL dalam USD per 0,01 lot.
"""
import math

import numpy as np
import pandas as pd

from . import engine as E
from .cycles import load
from .ema_sar import SWAP_LONG, ema, nights

OBVTV = dict(ma=9, slow=26, regLen=2, window=28, vLen=14)


# ------------------------------------------------------------------ indikator (aturan Pine)
def ema_na(src, n):
    k, out, p, s, cnt = 2 / (n + 1), np.full(len(src), np.nan), math.nan, 0.0, 0
    for i, v in enumerate(src):
        if math.isfinite(v):
            if math.isfinite(p):
                p = v * k + p * (1 - k)
            else:
                s += v
                cnt += 1
                if cnt == n:
                    p = s / n
        out[i] = p
    return out


def dema_na(src, n):
    e1 = ema_na(src, n)
    e2 = ema_na(e1, n)
    return 2 * e1 - e2


def sma_na(x, n):
    return pd.Series(x).rolling(n, min_periods=n).mean().values      # NaN di jendela -> NaN (sama dgn JS)


def stdev_na(x, n):
    return pd.Series(x).rolling(n, min_periods=n).std(ddof=0).values


def obv_tv(bars):
    o, h, l, c, vol = bars.o.values, bars.h.values, bars.l.values, bars.c.values, bars.v.values.astype(float)
    n = len(c)
    ada = (vol > 0).any()
    vv = np.where(vol > 0, vol, 0.0) if ada else (h - l) * 1e4
    step = np.sign(np.diff(c, prepend=c[0]))
    step[0] = 0
    v = np.cumsum(step * vv)
    smooth = sma_na(v, OBVTV["vLen"])
    vdev = stdev_na(v - smooth, OBVTV["window"])
    pdev = stdev_na(h - l, OBVTV["window"])
    with np.errstate(invalid="ignore", divide="ignore"):
        sh = (v - smooth) / vdev * pdev
    out = np.where(sh > 0, h + sh, l + sh)
    ma = dema_na(out, OBVTV["ma"])
    slow = ema_na(c, OBVTV["slow"])
    macd = ma - slow
    L = OBVTV["regLen"]
    tt = np.full(n, np.nan)
    xs = np.arange(1, L + 1) + 1.0
    sx, sxx = xs.sum(), (xs * xs).sum()
    for i in range(L - 1, n):
        y = macd[i - L + 1: i + 1]
        sy, sxy = y.sum(), (y * xs).sum()
        m = (L * sxy - sx * sy) / (L * sxx - sx * sx)
        tt[i] = sy / L - m * sx / L + m + m * L
    garis, oc = np.full(n, np.nan), np.zeros(n, dtype=int)
    b, cum, oo = math.nan, 0.0, 0
    for i in range(n):
        s = tt[i]
        lalu = b if math.isfinite(b) else s
        if math.isfinite(s):
            cum += abs(s - lalu)
        ap = cum / i if i else math.nan
        baru = s if (s > lalu + ap or s < lalu - ap) else lalu
        if math.isfinite(b) and baru > b:
            oo = 1
        elif math.isfinite(b) and baru < b:
            oo = -1
        b = baru
        garis[i], oc[i] = b, oo
    return garis, oc


def h4_bias(m1, bars, tf_min):
    """Warna OBV TV dari bar H4 terakhir yang SUDAH tutup saat bar `bars` ditutup."""
    h4 = E.to_m2(m1.reset_index(), 240)
    _, oc = obv_tv(h4)
    s = pd.DataFrame({"close_t": h4.index + pd.Timedelta(hours=4), "oc": oc}).sort_values("close_t")
    q = pd.DataFrame({"t": bars.index + pd.Timedelta(minutes=tf_min)})
    m = pd.merge_asof(q, s, left_on="t", right_on="close_t", direction="backward")
    return m.oc.fillna(0).astype(int).values


# ------------------------------------------------------------------ runner generik
def flips(state):
    """Sinyal +1/-1 saat state berubah arah."""
    sig = np.zeros(len(state), dtype=int)
    prev = np.r_[0, state[:-1]]
    sig[(state == 1) & (prev != 1)] = 1
    sig[(state == -1) & (prev != -1)] = -1
    return sig


def run(bars, sig, allow=None, sesi=None, spread_on=True, swap=True):
    """sig: +1/-1 di close bar i. allow(i, side) -> boleh membuka posisi. Cross berlawanan selalu menutup."""
    o = bars.o.values
    sp = bars.sp.values if spread_on else np.zeros(len(bars))
    t = bars.index
    hour = t.hour.values
    rows, pos, ein, iin = [], 0, 0.0, 0
    for i in range(len(o) - 1):
        g = sig[i]
        if not g:
            continue
        j = i + 1
        if pos and g == -pos:
            exitp = o[j] if pos > 0 else o[j] + sp[j]
            pnl = (exitp - ein) * pos
            sw = nights(t[iin], t[j]) * SWAP_LONG if (swap and pos > 0) else 0.0
            rows.append((t[iin], t[j], pos, pnl, sw, pnl + sw))
            pos = 0
        if pos == 0:
            if sesi and not (sesi[0] <= hour[j] < sesi[1]):
                continue
            if allow is not None and not allow(i, g):
                continue
            pos, iin = g, j
            ein = o[j] + sp[j] if g > 0 else o[j]
    return pd.DataFrame(rows, columns=["t_in", "t_out", "side", "pnl_price", "swap", "pnl"])


def summary(tr):
    p = tr.pnl
    w, l = p[p > 0], p[p <= 0]
    eq = p.cumsum()
    yr = p.groupby(tr.t_out.dt.year).sum()
    hold = (tr.t_out - tr.t_in).dt.total_seconds().median() / 3600
    return dict(n=len(tr), win=(p > 0).mean(), avg_win=w.mean(), avg_loss=l.mean(), pf=w.sum() / -l.sum(),
                total=p.sum(), maxdd=(eq - eq.cummax()).min(), t=p.mean() / p.std() * np.sqrt(len(p)),
                yrs_pos=int((yr > 0).sum()), yrs=len(yr), pre2025=float(p[tr.t_out < "2025-01-01"].sum()),
                hold_h=hold, yearly={int(k): round(float(v)) for k, v in yr.items()})


def strategies(m1, tf):
    bars = E.to_m2(m1.reset_index(), tf)
    c = bars.c.values
    f, s, tr200 = ema(c, 9), ema(c, 21), ema(c, 200)
    ok = np.arange(len(c)) >= 199
    ema_state = np.where(f > s, 1, np.where(f < s, -1, 0))
    ema_sig = flips(ema_state)
    ema_sig[:21] = 0
    _, oc = obv_tv(bars)
    obv_sig = flips(oc)
    hb = h4_bias(m1, bars, tf)
    trend = lambda i, g: ok[i] and ((g > 0 and c[i] > tr200[i]) or (g < 0 and c[i] < tr200[i]))
    S = {
        "EMA 9/21": (ema_sig, None, None),
        "EMA 9/21 + EMA200 + sesi": (ema_sig, trend, (7, 20)),
        "OBV TV (biru=buy, merah=sell)": (obv_sig, None, None),
        "OBV TV + EMA200": (obv_sig, trend, None),
        "EMA 9/21 + EMA200 + OBV TV searah": (ema_sig, lambda i, g: trend(i, g) and oc[i] == g, None),
        "EMA 9/21 + EMA200 + bias OBV TV H4": (ema_sig, lambda i, g: trend(i, g) and hb[i] == g, None),
        "OBV TV + bias OBV TV H4": (obv_sig, lambda i, g: hb[i] == g, None),
    }
    return bars, S


def main():
    m1 = load("m1")
    m1 = m1[m1.index >= "2017-05-01"]
    res = {}
    for tf in (30, 60):
        bars, S = strategies(m1, tf)
        print(f"\n===== XAUUSD {'M30' if tf == 30 else 'H1'}  {bars.index[0].date()} .. {bars.index[-1].date()}  (dengan spread & swap)")
        for name, (sig, allow, sesi) in S.items():
            tr = run(bars, sig, allow, sesi)
            sm = summary(tr)
            res[(tf, name)] = sm
            print(f"{name:36s} trade {sm['n']:5d} win {sm['win']:.0%} untung ${sm['avg_win']:6.2f} rugi ${sm['avg_loss']:7.2f} "
                  f"PF {sm['pf']:.2f} total ${sm['total']:7,.0f} maxDD ${sm['maxdd']:6,.0f} t {sm['t']:+.2f} "
                  f"tahun+ {sm['yrs_pos']}/{sm['yrs']} sblm2025 ${sm['pre2025']:6,.0f} tahan~{sm['hold_h']:.0f}j")
    pd.to_pickle(res, "data_cache/obv_tv_result.pkl")
    return res


if __name__ == "__main__":
    main()
