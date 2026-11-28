"""Riset pola crypto di data Exness MT5 (H1), biaya akun Pro (spread per bar + swap long).

Semua parameter standar (tidak dioptimasi). Return dihitung per 1x notional (tanpa leverage).
Posisi ditentukan di close bar t, berlaku untuk return bar t+1.
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "data_cache" / "crypto"
START = "2018-03-01"
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def load_all(min_years=3.0):
    specs = pd.read_pickle(DIR / "specs.pkl")
    out = {}
    for f in sorted(DIR.glob("*_H1.pkl")):
        s = f.name.replace("_H1.pkl", "")
        d = pd.read_pickle(f).set_index("time").sort_index()
        d = d[~d.index.duplicated()]
        d = d[(d.close > 0) & (d.index >= START)]           # data Exness sebelum 2018 jarang & rusak
        if (d.index[-1] - d.index[0]).days / 365.25 < min_years:
            continue
        sp = d.spread_px.where(d.spread_px > 0)
        d["sp_pct"] = (sp / d.close).fillna((sp / d.close).median()).clip(upper=0.05)
        spec = specs.get(s, {})
        point = spec.get("point", 0.01)
        d["swap_long_pct"] = spec.get("swap_long", 0.0) * point / d.close if spec.get("swap_mode") == 1 else 0.0
        d["swap_short_pct"] = spec.get("swap_short", 0.0) * point / d.close if spec.get("swap_mode") == 1 else 0.0
        out[s] = d
    return out


def resample(d, rule):
    if rule == "1h":
        return d
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum",
           "sp_pct": "median", "swap_long_pct": "last", "swap_short_pct": "last"}
    return d.resample(rule).agg(agg).dropna(subset=["close"])


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values


# ------------------------------------------------------------------ posisi per strategi
def pos_ema_sar(b, use_trend=True):
    c = b.close.values
    f, s, t = ema(c, 9), ema(c, 21), ema(c, 200)
    pos = np.zeros(len(c))
    cur = 0
    for i in range(1, len(c)):
        g = 1 if (f[i - 1] <= s[i - 1] and f[i] > s[i]) else (-1 if (f[i - 1] >= s[i - 1] and f[i] < s[i]) else 0)
        if i < 200:
            g = 0
        if g:
            if cur == -g:
                cur = 0
            if cur == 0 and (not use_trend or (g > 0 and c[i] > t[i]) or (g < 0 and c[i] < t[i])):
                cur = g
        pos[i] = cur
    return pos


def pos_trend_sma(b, n=200):
    c = b.close
    return np.where(c > c.rolling(n).mean(), 1.0, 0.0)


def pos_tsmom(b, n=30):
    r = b.close.pct_change(n)
    return np.where(r > 0, 1.0, 0.0)


def pos_donchian(b, n=20, long_only=True):
    hi, lo = b.high.rolling(n).max().shift(), b.low.rolling(n).min().shift()
    c = b.close.values
    pos, cur = np.zeros(len(c)), 0
    for i in range(len(c)):
        if c[i] > hi.iloc[i]:
            cur = 1
        elif c[i] < lo.iloc[i]:
            cur = 0 if long_only else -1
        pos[i] = cur
    return pos


# ------------------------------------------------------------------ backtest return
def backtest(b, pos, per_year):
    c = b.close.values
    ret = np.r_[0, c[1:] / c[:-1] - 1]
    p = np.r_[0, pos[:-1]]                                   # posisi dari close sebelumnya
    dpos = np.abs(np.diff(np.r_[0, pos]))
    cost = np.r_[0, (dpos * b.sp_pct.values / 2)[:-1]]       # setengah spread per unit perubahan posisi
    # swap: dikenakan sekali per hari kalender untuk posisi yang dipegang melewati 21:00 UTC
    idx = b.index
    roll = np.r_[False, (idx[1:].normalize() + pd.Timedelta(hours=21) <= idx[1:]) &
                 (idx[:-1] < idx[1:].normalize() + pd.Timedelta(hours=21))] if per_year > 400 else np.ones(len(idx), bool)
    swap = np.where(p > 0, b.swap_long_pct.values, np.where(p < 0, b.swap_short_pct.values, 0.0)) * np.abs(p) * roll
    r = p * ret - cost + swap
    return pd.Series(r, index=idx)


def stats(r, per_year):
    r = r.dropna()
    if len(r) < 50 or r.std() == 0:
        return dict(cagr=np.nan, sharpe=np.nan, maxdd=np.nan, t=np.nan)
    eq = (1 + r).cumprod()
    yrs = len(r) / per_year
    return dict(cagr=eq.iloc[-1] ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0,
                sharpe=r.mean() / r.std() * math.sqrt(per_year), maxdd=(eq / eq.cummax() - 1).min(),
                t=r.mean() / r.std() * math.sqrt(len(r)), expo=None)


STRATS = {
    "EMA 9/21+EMA200 H1": ("1h", lambda b: pos_ema_sar(b), 24 * 365),
    "EMA 9/21+EMA200 H4": ("4h", lambda b: pos_ema_sar(b), 6 * 365),
    "EMA 9/21+EMA200 D1": ("1D", lambda b: pos_ema_sar(b), 365),
    "Long jika > SMA200 harian": ("1D", lambda b: pos_trend_sma(b, 200), 365),
    "Long jika > SMA50 harian": ("1D", lambda b: pos_trend_sma(b, 50), 365),
    "Momentum 30 hari (long/kas)": ("1D", lambda b: pos_tsmom(b, 30), 365),
    "Donchian 20 hari (long/kas)": ("1D", lambda b: pos_donchian(b, 20), 365),
    "Beli & tahan": ("1D", lambda b: np.ones(len(b)), 365),
}


def run_strategies(data):
    rows = []
    for name, (rule, fn, py) in STRATS.items():
        for s, d in data.items():
            b = resample(d, rule)
            pos = fn(b)
            r = backtest(b, pos, py)
            mid = r.index[0] + (r.index[-1] - r.index[0]) / 2
            a, h1, h2 = stats(r, py), stats(r[:mid], py), stats(r[mid:], py)
            bh = backtest(b, np.ones(len(b)), py)
            rows.append(dict(strategi=name, coin=s, mulai=str(b.index[0].date()), **{k: a[k] for k in ("cagr", "sharpe", "maxdd", "t")},
                             sharpe_h1=h1["sharpe"], sharpe_h2=h2["sharpe"], bh_sharpe=stats(bh, py)["sharpe"],
                             expo=float(np.mean(np.abs(pos))), trades=int(np.sum(np.abs(np.diff(pos)) > 0))))
    return pd.DataFrame(rows)


def seasonality(data):
    """Return per jam & per hari: rata-rata, t, dan persistensi paruh 1 vs paruh 2 (gabungan semua koin)."""
    out = {}
    for key, labels, m in (("hari", HARI, 7), ("jam", [f"{h:02d}" for h in range(24)], 24)):
        rows, h1s, h2s = [], [], []
        for s, d in data.items():
            r = np.log(d.close).diff().dropna()
            r.index.name = None
            k = r.index.dayofweek if key == "hari" else r.index.hour
            per = r.groupby([r.index.normalize(), k]).sum().rename("r").reset_index()
            per.columns = ["date", "k", "r"]
            mid = per.date.min() + (per.date.max() - per.date.min()) / 2
            per["half"] = np.where(per.date < mid, 1, 2)
            per["coin"] = s
            rows.append(per)
        P = pd.concat(rows)
        # rata-rata antar koin per tanggal-kategori dulu (koin sangat berkorelasi)
        P = P.groupby(["date", "k", "half"]).r.mean().reset_index()
        tab = []
        crit = _z_crit(m)
        for k, g in P.groupby("k"):
            x = g.r
            a, b = g[g.half == 1].r, g[g.half == 2].r
            tab.append(dict(k=labels[k], mean_bp=x.mean() * 1e4, t=x.mean() / x.std() * math.sqrt(len(x)),
                            h1_bp=a.mean() * 1e4, h2_bp=b.mean() * 1e4, pos=(x > 0).mean()))
        T = pd.DataFrame(tab)
        rho = T[["h1_bp", "h2_bp"]].rank().corr().iloc[0, 1]
        out[key] = dict(table=T, crit=crit, persist=rho, signif=list(T.k[T.t.abs() >= crit]))
    return out


def _z_crit(m, alpha=0.05):
    p = alpha / m / 2
    lo, hi = 0.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if 0.5 * math.erfc(mid / math.sqrt(2)) > p else (lo, mid)
    return round(hi, 2)


def main():
    data = load_all()
    print("koin:", {s: (str(d.index[0].date()), round(float(d.sp_pct.median() * 100), 3)) for s, d in data.items()})
    R = run_strategies(data)
    pd.set_option("display.width", 220)
    summ = R.groupby("strategi").agg(
        koin=("coin", "size"), sharpe_med=("sharpe", "median"), cagr_med=("cagr", "median"), maxdd_med=("maxdd", "median"),
        koin_positif=("sharpe", lambda x: int((x > 0).sum())), sharpe_h1=("sharpe_h1", "median"), sharpe_h2=("sharpe_h2", "median"),
        bh_sharpe=("bh_sharpe", "median"), expo=("expo", "median"), trades=("trades", "median"))
    print("\n=== Ringkasan per strategi (median antar koin) ===")
    print(summ.sort_values("sharpe_med", ascending=False).round(2).to_string())
    print("\n=== Detail per koin ===")
    print(R.pivot_table(index="coin", columns="strategi", values="sharpe").round(2).to_string())
    print(R.pivot_table(index="coin", columns="strategi", values="maxdd").round(2).to_string())
    S = seasonality(data)
    for k, v in S.items():
        print(f"\n=== Musiman per {k}: ambang |t| {v['crit']}, persistensi paruh1 vs paruh2 {v['persist']:.2f}, signifikan {v['signif']}")
        print(v["table"].round(2).to_string(index=False))
    pd.to_pickle((R, S), DIR / "research_result.pkl")
    return R, S


if __name__ == "__main__":
    main()
