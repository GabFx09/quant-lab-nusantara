"""DeepChart: order-flow dari tick MT5 — footprint, delta, CVD, volume profile, time & sales.

Forex/CFD tidak punya volume terpusat dan Exness tidak mengirim order book. Maka:
- volume  = jumlah tick (perubahan harga) — proxy yang lazim untuk forex;
- beli/jual = aturan tick: bid naik = agresi beli, bid turun = agresi jual (tanpa perubahan = arah sebelumnya).
Semua fungsi hanya membaca data.
"""
import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import data
from .quant import f


def _ticks(symbol, hours):
    m = data.mt5()
    if m is None:
        raise ValueError("DeepChart butuh MT5 tersambung (data tick)")
    with data._lock:
        if not m.symbol_select(symbol, True):
            raise ValueError(f"Simbol {symbol} tidak ada di MT5")
        t = m.symbol_info_tick(symbol)
        info = m.symbol_info(symbol)
        end = t.time + 60
        tk = m.copy_ticks_range(symbol, datetime.fromtimestamp(end - hours * 3600, timezone.utc),
                                datetime.fromtimestamp(end, timezone.utc), m.COPY_TICKS_ALL)
    if tk is None or len(tk) < 50:
        raise ValueError("Data tick terlalu sedikit (pasar tutup?)")
    return tk, info


def _nice_step(x, point):
    """Bulatkan ke 1-2-2.5-5 x 10^n, minimal 1 point."""
    if not x or x <= 0:
        return point
    e = 10 ** math.floor(math.log10(x))
    for m in (1, 2, 2.5, 5, 10):
        if x <= m * e:
            return max(round(m * e, 10), point)
    return max(10 * e, point)


def _value_area(prices, vols, share=0.70):
    if not len(vols):
        return None, None, None
    i = int(np.argmax(vols))
    lo = hi = i
    tot, acc = vols.sum(), vols[i]
    while acc < share * tot and (lo > 0 or hi < len(vols) - 1):
        up = vols[hi + 1] if hi < len(vols) - 1 else -1
        dn = vols[lo - 1] if lo > 0 else -1
        if up >= dn:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += dn
    return prices[i], prices[hi], prices[lo]


def deepchart(symbol, tf_min=5, hours=4, step=None, max_bars=240):
    tf_min = int(tf_min) if int(tf_min) in (1, 2, 3, 5, 10, 15, 30, 60) else 5
    hours = max(0.5, min(float(hours), 24))
    tk, info = _ticks(symbol, hours)
    px = tk["bid"].astype(float)
    tms = tk["time_msc"].astype(np.int64)
    keep = np.r_[True, np.diff(px) != 0]                 # hanya tick yang mengubah harga
    px, tms, ask = px[keep], tms[keep], tk["ask"][keep].astype(float)
    d = np.sign(np.diff(px, prepend=px[0]))
    d = pd.Series(d).replace(0, np.nan).ffill().fillna(1).values   # +1 beli, -1 jual
    sec = tms // 1000
    bar = (sec // (tf_min * 60)) * (tf_min * 60)
    # ukuran level harga: ~ rentang bar median / 14
    df = pd.DataFrame({"bar": bar, "px": px, "dir": d})
    g = df.groupby("bar")["px"]
    rng = (g.max() - g.min()).median()
    if not step:
        step = _nice_step(rng / 14 if rng else info.point * 10, info.point)
    step = float(step)
    df["lvl"] = np.floor(df.px / step + 1e-9) * step
    df["buy"] = (df.dir > 0).astype(int)
    df["sell"] = (df.dir < 0).astype(int)
    ohlc = g.agg(["first", "max", "min", "last", "count"])
    bars_ix = ohlc.index[-max_bars:]
    lv = df[df.bar.isin(bars_ix)].groupby(["bar", "lvl"])[["sell", "buy"]].sum()
    digits = info.digits
    out_bars = []
    cvd = 0
    lv_groups = {b: grp for b, grp in lv.groupby(level=0)}
    for b in bars_ix:
        o, h, l, c, n = ohlc.loc[b]
        grp = lv_groups.get(b)
        levels = []
        delta = 0
        poc, pocv = None, -1
        if grp is not None:
            for (_, p), row in grp.iterrows():
                s_, b_ = int(row.sell), int(row.buy)
                levels.append([round(p, digits), s_, b_])
                delta += b_ - s_
                if s_ + b_ > pocv:
                    poc, pocv = round(p, digits), s_ + b_
        cvd += delta
        out_bars.append({"t": int(b), "o": f(o), "h": f(h), "l": f(l), "c": f(c), "v": int(n), "delta": delta,
                         "cvd": cvd, "poc": poc, "levels": levels})
    # volume profile seluruh jendela
    vp = df[df.bar.isin(bars_ix)].groupby("lvl")[["sell", "buy"]].sum().sort_index()
    vol = (vp.sell + vp.buy).values
    poc, vah, val = _value_area(vp.index.values, vol)
    last = int(len(px))
    tape = [{"t": int(tms[i]), "px": f(px[i]), "ask": f(ask[i]), "dir": int(d[i])} for i in range(max(0, last - 80), last)][::-1]
    tot_b, tot_s = int(df.buy.sum()), int(df.sell.sum())
    # kecepatan tick per menit (5 menit terakhir vs rata-rata)
    now = sec[-1]
    spd_now = int((sec > now - 300).sum()) / 5
    spd_avg = len(sec) / max((sec[-1] - sec[0]) / 60, 1)
    return {"symbol": symbol, "tf_min": tf_min, "hours": hours, "step": step, "digits": digits,
            "bars": out_bars, "profile": [[round(p, digits), int(r.sell), int(r.buy)] for p, r in vp.iterrows()],
            "poc": f(poc), "vah": f(vah), "val": f(val), "tape": tape,
            "stats": {"ticks": len(px), "buy": tot_b, "sell": tot_s, "delta": tot_b - tot_s,
                      "buy_share": f(tot_b / max(tot_b + tot_s, 1)), "speed_now": f(spd_now), "speed_avg": f(spd_avg),
                      "spread": f(float(np.median((ask - px)[-200:]))), "last": f(px[-1]), "last_t": int(tms[-1])},
            "note": "Volume = jumlah tick; beli/jual = aturan tick (perkiraan). Exness tidak menyediakan volume nyata/order book."}
