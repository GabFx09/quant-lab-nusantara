"""Mesin backtest scalping XAUUSD M2 dengan biaya realistis Exness.

Konvensi:
- Harga bar MT5 = BID. Ask = bid + SPREAD.
- Sinyal di close bar i -> entry di open bar i+1 (market order + slippage).
- Long: masuk di ask, keluar di bid. Short: masuk di bid, keluar di ask.
- SL/TP dicek di dalam bar memakai high/low. Jika SL dan TP kena di bar yang sama -> dianggap SL.
- Semua posisi ditutup paling lambat FLAT_HOUR UTC (sebelum rollover & swap).
- PnL dalam USD per 1 ons (= 0,01 lot). Kalikan 100 untuk 1 lot.
"""
import itertools

import numpy as np
import pandas as pd

SPREAD = 0.168          # USD, terukur dari tick Exness
SLIP = 0.05             # USD per sisi untuk market order & stop
FLAT_HOUR = 20          # tutup semua posisi di bar terakhir sebelum 20:58 UTC
TRADE_HOURS = (1, 20)   # sinyal hanya 01:00–19:59 UTC
BAR_MIN = 2              # menit per bar; diubah lewat set_timeframe()


def set_timeframe(minutes):
    global BAR_MIN
    BAR_MIN = minutes


# ------------------------------------------------------------------ data & fitur
def to_m2(m1, minutes=2):
    cols = ["open", "high", "low", "close", "tick_volume"] + (["spread"] if "spread" in m1 else [])
    df = m1.set_index("time")[cols]
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}
    if "spread" in df:
        agg["spread"] = "max"
    m2 = df.resample(f"{minutes}min", label="left", closed="left").agg(agg).dropna(subset=["open"])
    m2 = m2.rename(columns={"open": "o", "high": "h", "low": "l", "close": "c", "tick_volume": "v"})
    # spread per bar dalam USD: yang lebih besar antara spread historis dan spread akun sekarang
    hist = m2.pop("spread") * 0.001 if "spread" in m2 else 0.0
    m2["sp"] = np.maximum(SPREAD, hist)
    return m2


def features(df):
    df = df.copy()
    pc = df.c.shift()
    tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    for n in (20, 50, 200):
        df[f"ema{n}"] = df.c.ewm(span=n, adjust=False).mean()
    d = df.c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / 7, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 7, adjust=False).mean()
    df["rsi7"] = 100 - 100 / (1 + up / dn)
    df["date"] = df.index.normalize()
    df["hour"] = df.index.hour
    df["mins"] = df.index.hour * 60 + df.index.minute
    tp = (df.h + df.l + df.c) / 3
    g = df.groupby("date")
    df["vwap"] = (tp * df.v).groupby(df.date).cumsum() / df.v.groupby(df.date).cumsum()
    # indeks bar terakhir yang boleh dipegang hari itu
    last_ok = df.index.hour < FLAT_HOUR
    pos = np.arange(len(df))
    lo = pd.Series(np.where(last_ok, pos, -1), index=df.index).groupby(df.date).transform("max")
    df["flat_idx"] = lo.values
    df["can_trade"] = (df.hour >= TRADE_HOURS[0]) & (df.hour < TRADE_HOURS[1])
    # range sesi Asia (00:00–06:59) & pra-NY (12:00–13:29), diketahui setelah sesi selesai
    asia = df[df.hour < 7].groupby("date").agg(ah=("h", "max"), al=("l", "min"))
    ny = df[(df.mins >= 720) & (df.mins < 810)].groupby("date").agg(nh=("h", "max"), nl=("l", "min"))
    df = df.join(asia, on="date").join(ny, on="date")
    del g
    return df


# ------------------------------------------------------------------ simulasi
def simulate(df, sig, spread=SPREAD, slip=SLIP):
    """sig: DataFrame dengan kolom i (indeks bar sinyal), side (+1/-1), sl, tp, maxb (bar).
    Spread per bar diambil dari kolom sp (jika ada), diskalakan relatif terhadap SPREAD."""
    o, h, l, c = df.o.values, df.h.values, df.l.values, df.c.values
    sp = df.sp.values * (spread / SPREAD) if "sp" in df else np.full(len(df), spread)
    flat = df.flat_idx.values
    n = len(df)
    out = []
    busy_until = -1
    for i, side, sl, tp, maxb in sig[["i", "side", "sl", "tp", "maxb"]].itertuples(index=False):
        e = int(i) + 1
        if e <= busy_until or e >= n or flat[e] < e:
            continue
        end = min(e + int(maxb) - 1, int(flat[e]), n - 1)
        if side > 0:
            entry = o[e] + sp[e] + slip
            stop, take = entry - sl, entry + tp
            hs, ls = h[e:end + 1], l[e:end + 1]
            hit_sl = ls <= stop
            hit_tp = hs >= take
        else:
            entry = o[e] - slip
            stop, take = entry + sl, entry - tp
            hs, ls = h[e:end + 1] + sp[e:end + 1], l[e:end + 1] + sp[e:end + 1]
            hit_sl = hs >= stop
            hit_tp = ls <= take
        k_sl = int(np.argmax(hit_sl)) if hit_sl.any() else 10 ** 9
        k_tp = int(np.argmax(hit_tp)) if hit_tp.any() else 10 ** 9
        if k_sl == 10 ** 9 and k_tp == 10 ** 9:
            k, why = end - e, "waktu"
            px = c[end] - slip if side > 0 else c[end] + sp[end] + slip
        elif k_sl <= k_tp:
            k, why = k_sl, "SL"
            px = stop - slip if side > 0 else stop + slip
        else:
            k, why = k_tp, "TP"
            px = take
        x = e + k
        pnl = (px - entry) * side
        out.append((e, x, side, entry, px, pnl, pnl / sl, why))
        busy_until = x
    t = pd.DataFrame(out, columns=["e", "x", "side", "entry", "exit", "pnl", "R", "why"])
    if len(t):
        t["time"] = df.index[t.e.values]
    return t


# ------------------------------------------------------------------ strategi
def _sig(df, mask_long, mask_short, sl, tp, max_minutes):
    maxb = max(1, int(max_minutes // BAR_MIN))
    ok = df.can_trade.values & np.isfinite(sl) & (sl > 0)
    rows = []
    for m, side in ((mask_long, 1), (mask_short, -1)):
        idx = np.where(np.asarray(m) & ok)[0]
        rows.append(pd.DataFrame({"i": idx, "side": side, "sl": sl[idx], "tp": tp[idx], "maxb": maxb}))
    return pd.concat(rows).sort_values("i").reset_index(drop=True)


def first_per_day(df, mask):
    m = pd.Series(np.asarray(mask), index=df.index)
    return (m & (m.groupby(df.date).cumsum() == 1)).values


def s_london_orb(df, k, R):
    win = (df.mins >= 420) & (df.mins < 660)
    up = first_per_day(df, win & (df.c > df.ah))
    dn = first_per_day(df, win & (df.c < df.al))
    sl = (k * df.atr).values
    return _sig(df, up, dn, sl, R * sl, 240)


def s_ny_orb(df, k, R):
    win = (df.mins >= 810) & (df.mins < 960)
    up = first_per_day(df, win & (df.c > df.nh))
    dn = first_per_day(df, win & (df.c < df.nl))
    sl = (k * df.atr).values
    return _sig(df, up, dn, sl, R * sl, 180)


def s_ema_pullback(df, k, R, overlap):
    trend_up = (df.ema50 > df.ema200) & (df.c > df.ema200)
    trend_dn = (df.ema50 < df.ema200) & (df.c < df.ema200)
    up = trend_up & (df.l <= df.ema20) & (df.c > df.ema20) & (df.c > df.o)
    dn = trend_dn & (df.h >= df.ema20) & (df.c < df.ema20) & (df.c < df.o)
    if overlap:
        sess = (df.mins >= 720) & (df.mins < 960)
        up, dn = up & sess, dn & sess
    sl = (k * df.atr).values
    return _sig(df, up, dn, sl, R * sl, 120)


def s_vwap_revert(df, z, k, asia):
    dev = (df.c - df.vwap) / df.atr
    up, dn = dev < -z, dev > z
    if asia:
        sess = df.hour < 7
        up, dn = up & sess, dn & sess
    sl = (k * df.atr).values
    tp = (df.vwap - df.c).abs().values
    tp = np.maximum(tp, 0.3 * sl)
    return _sig(df, up, dn, sl, tp, 120)


def s_rsi_dip(df, th, k, R):
    up = (df.rsi7 < th) & (df.ema50 > df.ema200)
    dn = (df.rsi7 > 100 - th) & (df.ema50 < df.ema200)
    sl = (k * df.atr).values
    return _sig(df, up, dn, sl, R * sl, 60)


def s_burst(df, m, k, R):
    rng = df.h - df.l
    pos = (df.c - df.l) / rng.replace(0, np.nan)
    up = (rng > m * df.atr.shift()) & (pos > 0.8) & (df.c > df.h.shift())
    dn = (rng > m * df.atr.shift()) & (pos < 0.2) & (df.c < df.l.shift())
    sl = (k * df.atr).values
    return _sig(df, up, dn, sl, R * sl, 30)


def s_random(df, k, R, seed):
    rs = np.random.default_rng(seed)
    pick = rs.random(len(df)) < BAR_MIN / 60
    side = rs.random(len(df)) < 0.5
    sl = (k * df.atr).values
    return _sig(df, pick & side, pick & ~side, sl, R * sl, 120)


FAMILIES = {
    "London breakout": (s_london_orb, {"k": [1.0, 1.5, 2.5], "R": [1.0, 1.5, 2.0, 3.0]},
                        "Tembus high/low sesi Asia (00–07 UTC) saat London buka, 07:00–11:00 UTC. Satu trade per arah per hari."),
    "New York breakout": (s_ny_orb, {"k": [1.0, 1.5, 2.5], "R": [1.0, 1.5, 2.0, 3.0]},
                          "Tembus range 12:00–13:30 UTC setelah sesi New York buka, 13:30–16:00 UTC."),
    "EMA pullback": (s_ema_pullback, {"k": [1.0, 1.5, 2.5], "R": [1.0, 1.5, 2.0], "overlap": [False, True]},
                     "Searah tren (EMA50 vs EMA200), masuk saat harga menyentuh EMA20 lalu memantul."),
    "VWAP reversion": (s_vwap_revert, {"z": [1.5, 2.5, 4.0], "k": [1.0, 2.0, 3.0], "asia": [False, True]},
                       "Harga menyimpang jauh dari VWAP harian (dalam satuan ATR), target kembali ke VWAP."),
    "RSI dip": (s_rsi_dip, {"th": [10, 20, 30], "k": [1.0, 1.5, 2.5], "R": [1.0, 1.5, 2.0]},
                "RSI(7) ekstrem searah tren: beli saat oversold di tren naik, jual saat overbought di tren turun."),
    "Momentum burst": (s_burst, {"m": [1.5, 2.0, 3.0], "k": [1.0, 1.5, 2.5], "R": [1.0, 1.5, 2.0]},
                       "Candle besar (>m×ATR) yang tutup di ujungnya, diikuti searah. Maksimal 30 menit."),
}


def grid(params):
    keys = list(params)
    for combo in itertools.product(*params.values()):
        yield dict(zip(keys, combo))


def all_trades(df, spread=SPREAD, slip=SLIP):
    """Simulasikan setiap kombinasi parameter tiap keluarga di seluruh data."""
    res = {}
    for fam, (fn, params, _) in FAMILIES.items():
        for p in grid(params):
            res[(fam, tuple(p.items()))] = simulate(df, fn(df, **p), spread, slip)
    return res
