"""Indikator, backtest jujur (biaya spread + swap), scanner sinyal, analitik risiko, kalkulator lot."""
import math

import numpy as np
import pandas as pd

from . import data


def f(x):
    """float aman untuk JSON (NaN/inf -> None)."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(d, n=14):
    pc = d.close.shift()
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


# ------------------------------------------------------------------ strategi (posisi di close bar t)
def pos_ema_cross(d, fast=9, slow=21, trend=200, long_only=False):
    c = d.close.values
    fe, se, te = ema(d.close, fast).values, ema(d.close, slow).values, ema(d.close, trend).values
    pos, cur = np.zeros(len(c)), 0
    for i in range(1, len(c)):
        g = 1 if (fe[i - 1] <= se[i - 1] and fe[i] > se[i]) else (-1 if (fe[i - 1] >= se[i - 1] and fe[i] < se[i]) else 0)
        if i < trend:
            g = 0
        if g:
            if cur == -g:
                cur = 0
            ok = trend <= 0 or (g > 0 and c[i] > te[i]) or (g < 0 and c[i] < te[i])
            if cur == 0 and ok and not (long_only and g < 0):
                cur = g
        pos[i] = cur
    return pos


def adx(d, n=14):
    up, dn = d.high.diff(), -d.low.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(d, n).values
    rma = lambda x: pd.Series(x, index=d.index).ewm(alpha=1 / n, adjust=False).mean().values
    pdi, ndi = 100 * rma(pdm) / a, 100 * rma(ndm) / a
    return rma(100 * np.abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-9))


def pos_ema_smart(d, fast=9, slow=21, trend=200, max_atr=1.0, fails=2, adx_min=0, long_only=False, **_):
    """EMA cross + EMA200, hanya jika close < max_atr x ATR dari EMA lambat ("jangan kejar"),
    dan hanya setelah `fails` sinyal cross sebelumnya gagal beruntun. Sinyal gagal = trade bayangan
    (masuk open bar sesudah cross, keluar di cross berikutnya) rugi; hasilnya dinilai di close bar
    cross berikutnya, jadi tidak memakai data masa depan. adx_min > 0 = filter ADX tambahan."""
    c, o = d.close.values, d.open.values
    fe, se, te = ema(d.close, fast).values, ema(d.close, slow).values, ema(d.close, trend).values
    a = atr(d).values
    ad = adx(d) if adx_min > 0 else None
    pos, cur = np.zeros(len(c)), 0
    streak, shadow = 0, None          # shadow = (arah, harga masuk)
    for i in range(1, len(c)):
        g = 1 if (fe[i - 1] <= se[i - 1] and fe[i] > se[i]) else (-1 if (fe[i - 1] >= se[i - 1] and fe[i] < se[i]) else 0)
        if g:
            if shadow is not None:
                streak = streak + 1 if (c[i] - shadow[1]) * shadow[0] < 0 else 0
            shadow = (g, o[i + 1]) if i + 1 < len(c) else None
            if cur == -g:
                cur = 0
            ok = (i >= trend and ((g > 0 and c[i] > te[i]) or (g < 0 and c[i] < te[i]))
                  and abs(c[i] - se[i]) < max_atr * a[i] and streak >= fails
                  and (ad is None or ad[i] > adx_min) and not (long_only and g < 0))
            if cur == 0 and ok:
                cur = g
        pos[i] = cur
    return pos


def pos_sma_trend(d, n=200, **_):
    return np.where(d.close > d.close.rolling(n).mean(), 1.0, 0.0)


def pos_donchian(d, n=20, long_only=True, **_):
    hi, lo = d.high.rolling(n).max().shift().values, d.low.rolling(n).min().shift().values
    c = d.close.values
    pos, cur = np.zeros(len(c)), 0
    for i in range(len(c)):
        if c[i] > hi[i]:
            cur = 1
        elif c[i] < lo[i]:
            cur = 0 if long_only else -1
        pos[i] = cur
    return pos


def pos_momentum(d, n=30, **_):
    return np.where(d.close.pct_change(n) > 0, 1.0, 0.0)


def pos_rsi_revert(d, n=14, lo=30, hi=70, **_):
    r = rsi(d.close, n).values
    pos, cur = np.zeros(len(r)), 0
    for i in range(len(r)):
        if cur == 0 and r[i] < lo:
            cur = 1
        elif cur == 1 and r[i] > 50:
            cur = 0
        pos[i] = cur
    return pos


def pos_hold(d, **_):
    return np.ones(len(d))


STRATEGIES = {
    "ema_cross": ("EMA cross + filter tren (EMA 9/21+200)", pos_ema_cross),
    "ema_smart": ("EMA cross + EMA200 + jangan kejar + setelah 2 gagal", pos_ema_smart),
    "sma_trend": ("Long jika di atas SMA", pos_sma_trend),
    "donchian": ("Donchian breakout", pos_donchian),
    "momentum": ("Momentum (long/kas)", pos_momentum),
    "rsi_revert": ("RSI mean-reversion (long)", pos_rsi_revert),
    "hold": ("Beli & tahan", pos_hold),
}


def bars_per_year(idx):
    yrs = (idx[-1] - idx[0]).days / 365.25
    return len(idx) / yrs if yrs > 0 else 252


def _streak(tr):
    best = cur = 0
    for x in tr:
        cur = cur + 1 if x <= 0 else 0
        best = max(best, cur)
    return best


def stats(r, per_year, trades=None):
    r = r.dropna()
    if len(r) < 20 or r.std() == 0:
        return {"n_bars": len(r)}
    eq = (1 + r).cumprod()
    yrs = len(r) / per_year
    out = {"n_bars": len(r), "total": f(eq.iloc[-1] - 1),
           "cagr": f(eq.iloc[-1] ** (1 / yrs) - 1) if eq.iloc[-1] > 0 else -1.0,
           "vol": f(r.std() * math.sqrt(per_year)), "sharpe": f(r.mean() / r.std() * math.sqrt(per_year)),
           "maxdd": f((eq / eq.cummax() - 1).min()), "t": f(r.mean() / r.std() * math.sqrt(len(r)))}
    if trades:
        tr = np.array([t["ret"] for t in trades])
        w, l = tr[tr > 0], tr[tr <= 0]
        out.update({"trades": len(tr), "winrate": f(len(w) / len(tr)) if len(tr) else None,
                    "pf": f(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else None,
                    "avg_trade": f(tr.mean()) if len(tr) else None,
                    "worst_trade": f(tr.min()) if len(tr) else None, "best_trade": f(tr.max()) if len(tr) else None,
                    "med_loss": f(np.median(l)) if len(l) else None, "avg_win": f(w.mean()) if len(w) else None,
                    "loss_streak": _streak(tr),
                    "t_trades": f(tr.mean() / tr.std() * math.sqrt(len(tr))) if len(tr) > 2 and tr.std() > 0 else None})
    return out


def _net_returns(d, pos, tf, sp, cost_pct=None, slip_pct=0.0, use_swap=True):
    """Return per bar setelah biaya. Posisi di close bar t berlaku untuk bar t+1."""
    c = d.close.values
    ret = np.r_[0, c[1:] / c[:-1] - 1]
    p = np.r_[0, pos[:-1]]
    if cost_pct is None:
        s = (d.spread_px / d.close).where(d.spread_px > 0)
        sp_pct = s.fillna(s.median()).fillna(0.0002).clip(upper=0.05).values
        cost_src = "spread historis per bar" if s.notna().any() else "asumsi 0,02%"
    else:
        sp_pct = np.full(len(d), cost_pct / 100)
        cost_src = f"manual {cost_pct}%"
    dpos = np.abs(np.diff(np.r_[0, pos]))
    cost = np.r_[0, (dpos * (sp_pct / 2 + slip_pct / 100))[:-1]]
    swap = np.zeros(len(d))
    if use_swap and sp["swap_mode"] == 1:   # swap dalam poin per lot per malam
        frac = min(data.TF_MIN[tf] / 60 / 24, 1.0)
        sl = sp["swap_long"] * sp["point"] / c * frac
        ss = sp["swap_short"] * sp["point"] / c * frac
        swap = np.where(p > 0, sl, np.where(p < 0, ss, 0.0)) * np.abs(p)
    return pd.Series(p * ret - cost + swap, index=d.index), sp_pct, swap, cost_src, p


def trim_sparse(d, tf):
    """Buang awal riwayat intraday yang sebenarnya bar harian (mis. 'H1' XAUUSD 2014-2017 di MT5 = 1 bar/hari).
    Acuan = median bar per hari pada 60 hari terakhir; potong sampai hari terakhir yang median 10 harinya <= separuh acuan."""
    if tf == "D1" or len(d) < 300:
        return d
    n = d.groupby(d.index.normalize()).size()
    ref = n.tail(60).median()
    if ref < 2:
        return d
    med = n.rolling(10, min_periods=5).median()
    bad = med.index[med <= 0.5 * ref]
    return d[d.index >= bad[-1] + pd.Timedelta(days=1)] if len(bad) else d


def _load(symbol, tf, bars, start=None):
    d, src = data.rates(symbol, tf, bars)
    d = trim_sparse(d, tf)
    if start:
        d = d[d.index >= pd.Timestamp(start)]
    if len(d) < 300:
        raise ValueError("Data terlalu sedikit untuk backtest (butuh minimal 300 bar)")
    return d.copy(), src


def backtest(symbol, tf="H4", strategy="ema_cross", params=None, bars=20000, cost_pct=None, slip_pct=0.0,
             use_swap=True, start=None, size=1.0):
    params = params or {}
    d, src = _load(symbol, tf, bars, start)
    sp = data.spec(symbol)
    name, fn = STRATEGIES[strategy]
    pos = fn(d, **params)
    c = d.close.values
    r, sp_pct, swap, cost_src, p = _net_returns(d, pos, tf, sp, cost_pct, slip_pct, use_swap)
    r = r * size                    # ukuran posisi = size x modal

    trades, cur, entry_i = [], 0, None
    for i in range(len(pos)):
        if pos[i] != cur:
            if cur != 0 and entry_i is not None:
                rr = size * (cur * (c[i] / c[entry_i] - 1) - (sp_pct[entry_i] + sp_pct[i]) / 2 - 2 * slip_pct / 100
                             + swap[entry_i + 1:i + 1].sum())
                trades.append({"entry": str(d.index[entry_i]), "exit": str(d.index[i]), "side": int(cur),
                               "entry_px": f(c[entry_i]), "exit_px": f(c[i]), "bars": i - entry_i, "ret": f(rr)})
            cur, entry_i = pos[i], i
    py = bars_per_year(d.index)
    half = len(r) // 2
    tr_a = [t for t in trades if t["exit"] < str(d.index[half])]
    tr_b = [t for t in trades if t["entry"] >= str(d.index[half])]
    eq = (1 + r).cumprod()
    bh = d.close / d.close.iloc[0]
    dd = eq / eq.cummax() - 1
    step = max(1, len(eq) // 1500)
    yearly = r.groupby(r.index.year).apply(lambda x: (1 + x).prod() - 1)
    monthly = r.groupby([r.index.year, r.index.month]).apply(lambda x: (1 + x).prod() - 1)
    tr = np.array([t["ret"] for t in trades]) if trades else np.array([])
    hist = np.histogram(tr * 100, bins=24) if len(tr) > 5 else None
    return {"symbol": symbol, "tf": tf, "strategy": name, "params": params, "source": src, "cost": cost_src, "size": size,
            "swap": bool(use_swap and sp["swap_mode"] == 1), "from": str(d.index[0]), "to": str(d.index[-1]),
            "all": stats(r, py, trades), "first_half": stats(r.iloc[:half], py, tr_a),
            "second_half": stats(r.iloc[half:], py, tr_b),
            "yearly": {int(k): f(v) for k, v in yearly.items()},
            "monthly": [[int(y), int(m), f(v)] for (y, m), v in monthly.items()],
            "equity": [[int(t.timestamp()), f(v), f(b), f(x)] for t, v, b, x in
                       zip(eq.index[::step], eq.values[::step], bh.values[::step], dd.values[::step])],
            "hist": {"counts": hist[0].tolist(), "edges": [f(x) for x in hist[1]]} if hist else None,
            "trades": trades[-300:], "exposure": f(np.mean(np.abs(p)))}


def optimize(symbol, tf="H4", bars=20000, fasts=(5, 7, 9, 12, 15, 20), slows=(21, 30, 40, 50, 75, 100),
             trend=200, start=None, use_swap=True):
    """Uji ketahanan: Sharpe untuk setiap kombinasi EMA cepat x lambat. Edge yang nyata = area luas
    yang positif, bukan satu titik terbaik."""
    d, src = _load(symbol, tf, bars, start)
    sp = data.spec(symbol)
    py = bars_per_year(d.index)
    half = len(d) // 2
    grid = []
    for fa in fasts:
        row = []
        for sl in slows:
            if fa >= sl:
                row.append(None)
                continue
            pos = pos_ema_cross(d, fa, sl, trend)
            r = _net_returns(d, pos, tf, sp, use_swap=use_swap)[0]
            a, b = stats(r.iloc[:half], py), stats(r.iloc[half:], py)
            st = stats(r, py)
            row.append({"sharpe": st.get("sharpe"), "t": st.get("t"), "cagr": st.get("cagr"),
                        "maxdd": st.get("maxdd"), "is": a.get("sharpe"), "oos": b.get("sharpe")})
        grid.append(row)
    cells = [c for row in grid for c in row if c and c["sharpe"] is not None]
    pos_share = sum(c["sharpe"] > 0 for c in cells) / len(cells) if cells else None
    both = sum((c["is"] or 0) > 0 and (c["oos"] or 0) > 0 for c in cells) / len(cells) if cells else None
    return {"symbol": symbol, "tf": tf, "source": src, "from": str(d.index[0]), "to": str(d.index[-1]),
            "fasts": list(fasts), "slows": list(slows), "trend": trend, "grid": grid,
            "share_positive": f(pos_share), "share_both_halves": f(both), "n_tests": len(cells)}


def seasonality(symbol, bars=80000, start=None):
    """Rata-rata return & range per jam (UTC) dan per hari, dengan t-stat dan ambang Bonferroni."""
    from statistics import NormalDist
    d, src = _load(symbol, "H1", bars, start)
    r = d.close.pct_change().dropna()
    rng = ((d.high - d.low) / d.close).loc[r.index]
    hours = []
    for k in range(24):
        m = r.index.hour == k
        x = r[m]
        if len(x) < 30:
            continue
        hours.append({"k": k, "n": len(x), "mean_bp": f(x.mean() * 1e4), "range_pct": f(rng[m].mean() * 100),
                      "up_share": f((x > 0).mean()),
                      "t": f(x.mean() / x.std() * math.sqrt(len(x))) if x.std() else None})
    dr = r.groupby(r.index.normalize()).apply(lambda x: (1 + x).prod() - 1)
    days = []
    for k in range(7):
        x = dr[dr.index.dayofweek == k]
        if len(x) >= 20:
            days.append({"k": k, "n": len(x), "mean_bp": f(x.mean() * 1e4), "up_share": f((x > 0).mean()),
                         "t": f(x.mean() / x.std() * math.sqrt(len(x))) if x.std() else None})
    n_tests = len(hours) + len(days)
    thr = NormalDist().inv_cdf(1 - 0.05 / 2 / max(n_tests, 1))
    return {"symbol": symbol, "source": src, "from": str(d.index[0]), "to": str(d.index[-1]),
            "hours": hours, "days": days, "t_threshold": f(thr)}


# ------------------------------------------------------------------ grafik & scanner
CHART_SIGNALS = {"ema_cross": "EMA cross + filter EMA200",
                 "ema_smart": "EMA cross + EMA200 + jangan kejar (<1 ATR) + setelah 2 gagal", "sma_trend": "Long di atas SMA 200",
                 "donchian": "Donchian 20 (long)", "momentum": "Momentum 30 (long)", "none": "Tanpa sinyal"}


def chart(symbol, tf="H1", n=1000, fast=9, slow=21, trend=200, sig="ema_cross", sma_n=200):
    look = max(trend, sma_n, 60)
    d, src = data.rates(symbol, tf, n + look)
    fe, se, te = ema(d.close, fast), ema(d.close, slow), ema(d.close, trend)
    sma = d.close.rolling(sma_n).mean()
    r = rsi(d.close)
    if sig == "sma_trend":
        pos = pos_sma_trend(d, n=sma_n)
    elif sig == "donchian":
        pos = pos_donchian(d, n=20)
    elif sig == "momentum":
        pos = pos_momentum(d, n=30)
    elif sig == "none":
        pos = np.zeros(len(d))
    elif sig == "ema_smart":
        st, _ = smart_setup(symbol, tf)       # setelan per pair (sama dengan scanner)
        pos = pos_ema_smart(d, fast, slow, trend, fails=st["fails"], max_atr=st["max_atr"] or 1e9)
    else:
        sig = "ema_cross"
        pos = pos_ema_cross(d, fast, slow, trend)
    pos = np.nan_to_num(np.asarray(pos, dtype=float))
    d = d.tail(n)
    k = len(d)
    fe, se, te, sma, r, pos = fe.tail(k), se.tail(k), te.tail(k), sma.tail(k), r.tail(k), pos[-k:]
    ts = [int(t.timestamp()) for t in d.index]
    marks = []
    for i in range(1, k):
        if pos[i] != pos[i - 1]:
            marks.append({"time": ts[i], "pos": int(pos[i]), "prev": int(pos[i - 1])})
    full, _ = data.rates(symbol, tf, n + look)
    cl = full.close
    mid, sd = cl.rolling(20).mean(), cl.rolling(20).std()
    macd = ema(cl, 12) - ema(cl, 26)
    macd_sig = ema(macd, 9)
    a = atr(full)
    day = full.index.normalize()
    tp = (full.high + full.low + full.close) / 3
    vol = full.volume.replace(0, np.nan).fillna(1)
    vwap = (tp * vol).groupby(day).cumsum() / vol.groupby(day).cumsum()

    def T(x):
        return [[t, f(v)] for t, v in zip(ts, x.tail(k))]
    return {"symbol": symbol, "tf": tf, "source": src, "signal": sig, "signal_name": CHART_SIGNALS[sig],
            "sma": [[t, f(x)] for t, x in zip(ts, sma)], "sma_n": sma_n,
            "bb_up": T(mid + 2 * sd), "bb_mid": T(mid), "bb_dn": T(mid - 2 * sd), "vwap": T(vwap),
            "macd": T(macd), "macd_sig": T(macd_sig), "macd_hist": T(macd - macd_sig), "atr": T(a),
            "candles": [[t, f(o), f(h), f(l), f(c), f(v)] for t, o, h, l, c, v in
                        zip(ts, d.open, d.high, d.low, d.close, d.volume)],
            "ema_fast": [[t, f(x)] for t, x in zip(ts, fe)], "ema_slow": [[t, f(x)] for t, x in zip(ts, se)],
            "ema_trend": [[t, f(x)] for t, x in zip(ts, te)], "rsi": [[t, f(x)] for t, x in zip(ts, r)],
            "markers": marks, "position": int(pos[-1]) if k else 0}


def fail_state(d, fast=9, slow=21):
    """Status 'sinyal gagal' EMA cross (logika sama dengan pos_ema_smart & EA v1.20).
    streak  = jumlah sinyal cross SELESAI yang gagal beruntun (tidak termasuk cross terakhir yang masih berjalan)
    live_*  = cross terakhir: arah, harga masuk, hasil berjalan dalam ATR
    next_streak = nilai streak bila cross berikutnya muncul SEKARANG (cross terakhir dihitung gagal jika sedang rugi)."""
    c, o = d.close.values, d.open.values
    fe, se = ema(d.close, fast).values, ema(d.close, slow).values
    a = atr(d).values
    streak, shadow, hist = 0, None, []
    for i in range(1, len(c)):
        g = 1 if (fe[i - 1] <= se[i - 1] and fe[i] > se[i]) else (-1 if (fe[i - 1] >= se[i - 1] and fe[i] < se[i]) else 0)
        if not g:
            continue
        if shadow is not None:
            ok = (c[i] - shadow[1]) * shadow[0] >= 0
            streak = 0 if ok else streak + 1
            hist.append(ok)
        shadow = (g, o[i + 1] if i + 1 < len(c) else c[i], i)
    if shadow is None:
        return {"streak": None}
    side, ent, i0 = shadow
    flt = (c[-1] - ent) * side
    return {"streak": streak, "live_side": int(side), "live_entry": f(ent), "live_bars": int(len(c) - 1 - i0),
            "live_atr": f(flt / a[-1]) if a[-1] else None,
            "next_streak": streak + 1 if flt < 0 else 0, "last5": [bool(x) for x in hist[-5:]]}


# Kandidat EMA smart per pair (scalp/ema_fails_grid.py, 28 Nov 2026): dipilih dari ~180 kombinasi,
# TIDAK lolos ambang uji banyak-percobaan (t ~3,6); masih harus dibuktikan di forward test (tab FWD). Pair lain: SIAP ENTRY tidak diberikan.
SMART_SETUPS = {
    ("XAUUSD", "H1"): {"fails": 2, "max_atr": 1.0, "note": "jangan kejar + 2x gagal · Sharpe 0,85 t 2,67"},
    ("ETHUSD", "H1"): {"fails": 3, "max_atr": None, "note": "tanpa jangan kejar + 3x gagal · Sharpe 0,96 t 2,50"},
}
SMART_DEFAULT = {"fails": 2, "max_atr": 1.0, "note": "bukan kandidat — hanya informasi"}


def smart_setup(symbol, tf):
    s = symbol.upper()
    for (k, t), v in SMART_SETUPS.items():
        if t == tf and (s == k or (s.startswith(k) and len(s) - len(k) <= 2)):   # mis. XAUUSDm
            return v, True
    return SMART_DEFAULT, False


def scan(symbols, tfs=("H1", "H4", "D1")):
    rows = []
    for s in symbols:
        for tf in tfs:
            try:
                d, src = data.rates(s, tf, 1500)
                c = d.close
                fe, se, te = ema(c, 9), ema(c, 21), ema(c, 200)
                pos = pos_ema_cross(d)
                fs = fail_state(d)
                st, valid = smart_setup(s, tf)
                smart = pos_ema_smart(d, fails=st["fails"], max_atr=st["max_atr"] or 1e9)
                cross = np.sign(fe - se)
                chg = np.where(cross.values[1:] != cross.values[:-1])[0]
                a = atr(d).iloc[-1]
                rows.append({"symbol": s, "tf": tf, "close": f(c.iloc[-1]), "ema_up": bool(fe.iloc[-1] > se.iloc[-1]),
                             "above_200": bool(c.iloc[-1] > te.iloc[-1]),
                             "bars_since_cross": int(len(c) - 2 - chg[-1]) if len(chg) else None,
                             "position": int(pos[-1]), "rsi": f(rsi(c).iloc[-1]), "atr": f(a),
                             "atr_pct": f(a / c.iloc[-1] * 100), "source": src,
                             "dist_atr": f(abs(c.iloc[-1] - se.iloc[-1]) / a) if a else None,
                             "smart_pos": int(smart[-1]), **fs})
                r = rows[-1]
                if r.get("live_side"):
                    # syarat entry EMA smart bila cross berikutnya (arah kebalikan cross aktif) muncul sekarang
                    nx = -r["live_side"]
                    r["next_side"] = nx
                    r["chk_fail"] = r["next_streak"] >= st["fails"]
                    r["chk_trend"] = bool(r["above_200"]) if nx > 0 else not r["above_200"]
                    r["chk_dist"] = None if st["max_atr"] is None else bool(r["dist_atr"] is not None and r["dist_atr"] < st["max_atr"])
                    r["ready_raw"] = bool(r["chk_fail"] and r["chk_trend"] and r["chk_dist"] is not False)
                    r["ready_entry"] = bool(valid and r["ready_raw"])
                r.update({"validated": valid, "set_fails": st["fails"], "set_max_atr": st["max_atr"], "set_note": st["note"]})
            except Exception as e:
                rows.append({"symbol": s, "tf": tf, "error": str(e)})
    return rows


# ------------------------------------------------------------------ analitik portofolio
def analytics(symbols, days=365, weights=None):
    closes = {}
    for s in symbols:
        try:
            d, _ = data.rates(s, "D1", days + 5)
            closes[s] = d.close.groupby(d.index.normalize()).last()
        except Exception:
            pass
    px = pd.DataFrame(closes).ffill().dropna().tail(days)
    rets = px.pct_change().dropna()
    per = {}
    for s in rets:
        r = rets[s]
        eq = (1 + r).cumprod()
        per[s] = {"ret": f(eq.iloc[-1] - 1), "vol": f(r.std() * math.sqrt(252)),
                  "sharpe": f(r.mean() / r.std() * math.sqrt(252)) if r.std() else None,
                  "maxdd": f((eq / eq.cummax() - 1).min()), "var95": f(-np.percentile(r, 5)),
                  "cvar95": f(-r[r <= np.percentile(r, 5)].mean()), "best": f(r.max()), "worst": f(r.min())}
    w = np.array([float(weights.get(s, 0)) for s in rets]) if weights else np.ones(rets.shape[1])
    w = w / w.sum() if w.sum() else np.ones(rets.shape[1]) / rets.shape[1]
    pr = rets.values @ w
    peq = np.cumprod(1 + pr)
    port = {"weights": {s: f(x) for s, x in zip(rets.columns, w)}, "ret": f(peq[-1] - 1),
            "vol": f(pr.std() * math.sqrt(252)), "sharpe": f(pr.mean() / pr.std() * math.sqrt(252)),
            "maxdd": f((peq / np.maximum.accumulate(peq) - 1).min()), "var95": f(-np.percentile(pr, 5)),
            "var95_param": f(-(pr.mean() - 1.645 * pr.std()))}
    corr = rets.corr()
    return {"from": str(px.index[0].date()) if len(px) else None, "to": str(px.index[-1].date()) if len(px) else None,
            "days": len(rets), "per_symbol": per, "portfolio": port, "symbols": list(corr.columns),
            "corr": [[f(x) for x in row] for row in corr.values]}


# ------------------------------------------------------------------ kalkulator lot
def risk_calc(symbol, balance, risk_pct, entry, stop, target=None, side=None):
    sp = data.spec(symbol)
    q = data.quote(symbol)
    dist = abs(entry - stop)
    if dist <= 0:
        raise ValueError("Jarak stop loss harus > 0")
    side = side or (1 if stop < entry else -1)
    loss_per_lot = dist / sp["tick_size"] * sp["tick_value"]
    risk_usd = balance * risk_pct / 100
    raw = risk_usd / loss_per_lot
    step = sp["lot_step"] or 0.01
    lot = math.floor(raw / step + 1e-9) * step
    lot = min(lot, sp["max_lot"])
    too_small = lot < sp["min_lot"]
    spread = q["ask"] - q["bid"]
    spread_cost = spread / sp["tick_size"] * sp["tick_value"] * lot
    swap_night = 0.0
    if sp["swap_mode"] == 1:
        swap_night = (sp["swap_long"] if side > 0 else sp["swap_short"]) * sp["point"] / sp["tick_size"] * sp["tick_value"] * lot
    out = {"symbol": symbol, "spec_source": sp["source"], "side": "BUY" if side > 0 else "SELL", "lot": round(lot, 4),
           "lot_raw": f(raw), "too_small": too_small, "min_lot": sp["min_lot"], "risk_usd": f(risk_usd),
           "actual_risk_usd": f(lot * loss_per_lot), "loss_per_lot": f(loss_per_lot), "stop_dist": f(dist),
           "spread": f(spread), "spread_cost": f(spread_cost), "swap_per_night": f(swap_night),
           "bid": q["bid"], "ask": q["ask"], "notional": f(lot * sp["contract"] * entry)}
    if target:
        tdist = abs(target - entry)
        out.update({"rr": f(tdist / dist), "profit_usd": f(tdist / sp["tick_size"] * sp["tick_value"] * lot),
                    "breakeven_winrate": f(1 / (1 + tdist / dist))})
    return out


# ------------------------------------------------------------------ backtest portofolio
def portfolio(symbols, tf="H4", strategy="ema_cross", params=None, start=None, bars=30000, use_swap=True, size=1.0):
    """Strategi yang sama di beberapa simbol, bobot sama, rebalance tiap bar (tanpa leverage)."""
    params = params or {}
    name, fn = STRATEGIES[strategy]
    rets, per, srcs = {}, {}, set()
    for s in symbols:
        try:
            d, src = _load(s, tf, bars, start)
        except Exception as e:
            per[s] = {"error": str(e)}
            continue
        srcs.add(src)
        r = _net_returns(d, fn(d, **params), tf, data.spec(s), use_swap=use_swap)[0] * size
        rets[s] = r
        per[s] = stats(r, bars_per_year(d.index))
    if not rets:
        raise ValueError("Tidak ada data untuk simbol yang dipilih")
    R = pd.DataFrame(rets).sort_index()
    R = R[R.index >= max(r.index[0] for r in rets.values())].fillna(0.0)   # periode bersama
    port = R.mean(axis=1)
    py = bars_per_year(R.index)
    half = len(port) // 2
    eq = (1 + port).cumprod()
    dd = eq / eq.cummax() - 1
    step = max(1, len(eq) // 1500)
    comp = {s: [f(x) for x in (1 + R[s]).cumprod().values[::step]] for s in R}
    yearly = port.groupby(port.index.year).apply(lambda x: (1 + x).prod() - 1)
    return {"strategy": name, "tf": tf, "size": size, "symbols": list(R.columns), "source": ", ".join(sorted(srcs)),
            "from": str(R.index[0]), "to": str(R.index[-1]), "all": stats(port, py), "first_half": stats(port.iloc[:half], py),
            "second_half": stats(port.iloc[half:], py), "per_symbol": per,
            "corr": {"symbols": list(R.columns), "m": [[f(x) for x in row] for row in R.corr().values]},
            "yearly": {int(k): f(v) for k, v in yearly.items()},
            "time": [int(t.timestamp()) for t in eq.index[::step]], "equity": [f(x) for x in eq.values[::step]],
            "dd": [f(x) for x in dd.values[::step]], "components": comp}


# ------------------------------------------------------------------ peringkat semua pair x TF x strategi (job latar)
RANK_PARAMS = {"ema_cross": {}, "ema_smart": {}, "sma_trend": {"n": 200}, "donchian": {"n": 20}, "momentum": {"n": 30},
               "rsi_revert": {"n": 14, "lo": 30}, "hold": {}}
RANK_BARS = {"M15": 100000, "H1": 100000, "H4": 30000, "D1": 5000}
RANK = {"running": False, "done": 0, "total": 0, "rows": [], "current": "", "error": None, "started": None}


def rank_run(symbols, tfs, start, size=1.0):
    import gc
    import threading
    import time
    if RANK["running"]:
        raise ValueError("Peringkat sedang berjalan")
    RANK.update(running=True, done=0, total=len(symbols) * len(tfs), rows=[], error=None, started=time.time(),
                params={"symbols": symbols, "tfs": tfs, "start": start, "size": size})

    def job():
        try:
            for s in symbols:
                for tf in tfs:
                    RANK["current"] = f"{s} {tf}"
                    try:
                        d, src = _load(s, tf, RANK_BARS.get(tf, 30000), start)
                        sp = data.spec(s)
                        py = bars_per_year(d.index)
                        half = len(d) // 2
                        for k, prm in RANK_PARAMS.items():
                            if k == "hold" and tf != "D1":
                                continue
                            pos = STRATEGIES[k][1](d, **prm)
                            r = _net_returns(d, pos, tf, sp)[0] * size
                            a, b, st = stats(r.iloc[:half], py), stats(r.iloc[half:], py), stats(r, py)
                            RANK["rows"].append({"sym": s, "tf": tf, "strat": k, "name": STRATEGIES[k][0], "src": src,
                                                 "from": str(d.index[0].date()), "to": str(d.index[-1].date()),
                                                 "cagr": st.get("cagr"), "total": st.get("total"), "sharpe": st.get("sharpe"),
                                                 "maxdd": st.get("maxdd"), "t": st.get("t"), "is": a.get("sharpe"), "oos": b.get("sharpe"),
                                                 "trades": int((np.abs(np.diff(np.r_[0, pos])) > 0).sum() // 2),
                                                 "exposure": f(np.mean(np.abs(pos)))})
                        del d
                    except Exception as e:
                        RANK["rows"].append({"sym": s, "tf": tf, "strat": None, "error": str(e)})
                    data._cache.clear()      # hemat memori
                    gc.collect()
                    RANK["done"] += 1
        except Exception as e:
            RANK["error"] = str(e)
        finally:
            RANK["running"] = False
            RANK["current"] = ""
    threading.Thread(target=job, daemon=True).start()
    return rank_state()


def rank_state():
    from statistics import NormalDist
    ok = [r for r in RANK["rows"] if r.get("strat")]
    n = max(len(ok), 1)
    thr = NormalDist().inv_cdf(1 - 0.05 / 2 / n)
    return {k: RANK[k] for k in ("running", "done", "total", "current", "error", "started")} | {
        "rows": RANK["rows"], "n_tests": len(ok), "t_bonf": f(thr), "params": RANK.get("params")}
