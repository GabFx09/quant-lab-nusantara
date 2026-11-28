"""Riset siklus kalender XAUUSD + pengaruhnya pada strategi scalping.

Bagian A (M15, ~4 tahun): pola jam, hari, sesi, dan bulan pada return & volatilitas,
          dengan uji signifikansi yang dikoreksi untuk banyak pengujian (Bonferroni)
          dan uji persistensi (paruh pertama vs paruh kedua data).
Bagian B (M5, ~17 bulan): strategi scalping + filter/jadwal kalender, walk-forward mingguan.
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import engine as E
from .research import tstats

ROOT = Path(__file__).resolve().parent.parent
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
SESI = [("Asia", 0, 7), ("London", 7, 12), ("Overlap LDN-NY", 12, 16), ("NY sore", 16, 21)]


def sesi_of(hour):
    for name, a, b in SESI:
        if a <= hour < b:
            return name
    return "Rollover"


def z_crit(m, alpha=0.05):
    """Ambang |t| dua sisi dengan koreksi Bonferroni untuk m pengujian."""
    p = alpha / m / 2
    lo, hi = 0.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if 0.5 * math.erfc(mid / math.sqrt(2)) > p:
            lo = mid
        else:
            hi = mid
    return round(hi, 2)


def load(tf):
    d = pd.read_pickle(ROOT / "data_cache" / f"xau_{tf}_mt5.pkl")
    d["time"] = pd.to_datetime(d["time"])
    return d.set_index("time").sort_index()


# ------------------------------------------------------------------ Bagian A
def calendar_stats(m15):
    c = m15["close"]
    gap = m15.index.to_series().diff() > pd.Timedelta(minutes=30)
    r = np.log(c).diff().where(~gap)                    # buang return yang melompati akhir pekan
    df = pd.DataFrame({"r": r, "absr": r.abs()}).dropna()
    df["date"], df["hour"], df["wd"] = df.index.normalize(), df.index.hour, df.index.day_of_week
    df = df[df.wd < 5]
    mid = df.index[len(df) // 2]

    def table(key, labels, m):
        per = df.groupby(["date", key]).r.sum().reset_index()   # satu observasi per hari per kategori
        vol = df.groupby(key).absr.mean()
        rows = []
        for k, lab in labels:
            x = per[per[key] == k].r
            a, b = x[per.date < mid], x[per.date >= mid]
            rows.append(dict(key=lab, mean_bp=float(x.mean() * 1e4), t=float(x.mean() / x.std() * np.sqrt(len(x))),
                             pos=float((x > 0).mean()), n=int(len(x)), h1_bp=float(a.mean() * 1e4), h2_bp=float(b.mean() * 1e4),
                             vol=float(vol.get(k, np.nan) / df.absr.mean())))
        t = pd.DataFrame(rows)
        rho = t[["h1_bp", "h2_bp"]].rank().corr().iloc[0, 1]
        return dict(rows=t.round(4).to_dict("records"), crit=z_crit(m), persist=float(rho),
                    signif=[r["key"] for r in rows if abs(r["t"]) >= z_crit(m)])

    out = {"period": [str(df.index[0].date()), str(df.index[-1].date())], "split": str(mid.date())}
    out["hour"] = table("hour", [(h, f"{h:02d}") for h in range(0, 24) if (df.hour == h).any()], 24)
    out["weekday"] = table("wd", list(enumerate(HARI)), 5)
    df["sesi"] = df.hour.map(sesi_of)
    df["wdsesi"] = df.wd * 10 + df.sesi.map({s[0]: i for i, s in enumerate(SESI)}).fillna(9).astype(int)
    labs = [(w * 10 + i, f"{HARI[w]} · {s[0]}") for w in range(5) for i, s in enumerate(SESI)]
    out["wd_sesi"] = table("wdsesi", labs, len(labs))
    # bulan: return bulanan per bulan kalender
    mon = (np.exp(df.r.groupby(df.index.to_period("M")).sum()) - 1)
    mon = mon.iloc[1:-1]                                 # buang bulan pertama & terakhir yang tidak lengkap
    mrows = []
    for m in range(1, 13):
        x = mon[mon.index.month == m]
        mrows.append(dict(key=BULAN[m - 1], mean=float(x.mean()) if len(x) else None, n=int(len(x)),
                          pos=float((x > 0).mean()) if len(x) else None,
                          vals={str(p.year): round(float(v), 4) for p, v in x.items()}))
    out["month"] = dict(rows=mrows)
    # volatilitas per jam dalam dolar (rata-rata range bar M15) — relevan untuk biaya spread
    rng = (m15["high"] - m15["low"])
    out["range_hour"] = {f"{h:02d}": float(rng[rng.index.hour == h].median()) for h in range(24) if (rng.index.hour == h).any()}
    return out


# ------------------------------------------------------------------ Bagian B
TRAIN_W = 26          # 6 bulan data latih, dioptimasi ulang setiap minggu
MIN_TRADES = 30
SESI_CODE = {s[0]: i for i, s in enumerate(SESI)}
CATS = {"hari": ("wd", 5), "sesi": ("sesi_c", 5), "volreg": ("vol_c", 3)}
VOLREG = ["Sepi", "Normal", "Ramai"]


def enrich(trades, df, weeks):
    atr_rel = (df.atr / df.atr.rolling(int(20 * 24 * 60 / E.BAR_MIN), min_periods=500).median()).values
    edges = np.array(weeks, dtype="datetime64[ns]")
    for k in list(trades):
        t = trades[k]
        if not len(t):
            continue
        t = t[t.time.dt.day_of_week < 5].reset_index(drop=True)
        trades[k] = t
        if not len(t):
            continue
        t["wd"] = t.time.dt.day_of_week.values
        t["sesi"] = t.time.dt.hour.map(sesi_of)
        t["sesi_c"] = t.sesi.map(SESI_CODE).fillna(4).astype(int).values
        a = atr_rel[np.maximum(t.e.values - 1, 0)]
        t["vol_c"] = np.where(a < 0.85, 0, np.where(a > 1.2, 2, 1))
        t["wk"] = np.searchsorted(edges, t.time.values, side="right") - 1


class Book:
    """Ringkasan pnl per minggu (dan per kategori) per kombinasi, untuk seleksi cepat."""

    def __init__(self, trades, nW):
        self.t, self.nW = trades, nW
        self.S, self.N, self.SC, self.NC = {}, {}, {}, {}
        for k, t in trades.items():
            if not len(t):
                continue
            w = t.wk.values
            self.S[k] = np.concatenate([[0], np.cumsum(np.bincount(w, t.pnl.values, minlength=nW))])
            self.N[k] = np.concatenate([[0], np.cumsum(np.bincount(w, minlength=nW))])
            for v, (col, nc) in CATS.items():
                idx = w * nc + t[col].values
                sc = np.bincount(idx, t.pnl.values, minlength=nW * nc).reshape(nW, nc)
                ncnt = np.bincount(idx, minlength=nW * nc).reshape(nW, nc)
                self.SC[(k, v)] = np.vstack([np.zeros(nc), np.cumsum(sc, axis=0)])
                self.NC[(k, v)] = np.vstack([np.zeros(nc), np.cumsum(ncnt, axis=0)])

    def week(self, k, wi):
        t = self.t[k]
        a, b = np.searchsorted(t.wk.values, [wi, wi + 1])
        return t.iloc[a:b]


def wf(book, variant, families=None):
    keys = [k for k in book.S if families is None or k[0] in families]
    oos, n_skip = [], 0
    for wi in range(TRAIN_W, book.nW - 1):
        a, b = wi - TRAIN_W, wi
        if variant in ("base", "hari", "sesi", "volreg"):
            best, bp = None, 0.0
            for k in keys:
                if book.N[k][b] - book.N[k][a] >= MIN_TRADES:
                    p = book.S[k][b] - book.S[k][a]
                    if p > bp:
                        best, bp = k, p
            if best is None:
                n_skip += 1
                continue
            t = book.week(best, wi)
            if variant != "base" and len(t):
                col, nc = CATS[variant]
                sc = book.SC[(best, variant)][b] - book.SC[(best, variant)][a]
                cn = book.NC[(best, variant)][b] - book.NC[(best, variant)][a]
                bad = [c for c in range(nc) if sc[c] < 0 and cn[c] >= 5]
                t = t[~t[col].isin(bad)]
            if len(t):
                oos.append(t.assign(family=best[0]))
        else:
            v = {"jadwal_hari": "hari", "jadwal_sesi": "sesi"}[variant]
            col, nc = CATS[v]
            for c in range(nc):
                best, bp = None, 0.0
                for k in keys:
                    cnt = book.NC[(k, v)][b][c] - book.NC[(k, v)][a][c]
                    if cnt >= max(8, MIN_TRADES // 4):
                        p = book.SC[(k, v)][b][c] - book.SC[(k, v)][a][c]
                        if p > bp:
                            best, bp = k, p
                if best is None:
                    continue
                t = book.week(best, wi)
                t = t[t[col] == c]
                if len(t):
                    oos.append(t.assign(family=best[0]))
    t = pd.concat(oos, ignore_index=True).sort_values("time") if oos else pd.DataFrame(columns=["pnl", "R", "time", "why"])
    return t, n_skip


def insample_gain(trades, variant, families):
    keys = [k for k in trades if k[0] in families and len(trades[k]) >= MIN_TRADES]
    if not keys or variant not in CATS:
        return None
    best = max(keys, key=lambda k: trades[k].pnl.sum())
    t = trades[best]
    g = t.groupby(CATS[variant][0]).pnl.sum()
    return float(g[g > 0].sum() - t.pnl.sum())


def yearly_stats(t):
    if not len(t):
        return {}
    return {str(y): dict(n=int(len(g)), total=float(g.pnl.sum()), exp=float(g.pnl.mean()))
            for y, g in t.groupby(t.time.dt.year)}


def strategy_cycles(bars, minutes, spread=None):
    E.set_timeframe(minutes)
    df = E.features(bars)
    trades = E.all_trades(df, spread or E.SPREAD)
    weeks = list(pd.date_range(df.index[0].normalize() - pd.Timedelta(days=df.index[0].weekday()),
                               df.index[-1] + pd.Timedelta(days=7), freq="W-MON"))
    enrich(trades, df, weeks)
    book = Book(trades, len(weeks))
    variants = ["base", "hari", "sesi", "volreg", "jadwal_hari", "jadwal_sesi"]
    res = {"period": [str(df.index[0].date()), str(df.index[-1].date())], "test_from": str(weeks[TRAIN_W].date()),
           "atr_med": float(df.atr.median()), "sp_med": float(df.sp.median()), "fam": {}}
    for fam in list(E.FAMILIES) + ["SEMUA"]:
        fams = set(E.FAMILIES) if fam == "SEMUA" else {fam}
        row = {}
        for v in variants:
            t, skip = wf(book, v, fams)
            s = tstats(t)
            s["skip_weeks"] = skip
            s["is_gain"] = insample_gain(trades, v, fams)
            s["yearly"] = yearly_stats(t)
            row[v] = s
            row[v + "_trades"] = t
        bt = row["base_trades"]
        if len(bt):
            row["by_wd"] = {HARI[k]: tstats(g) for k, g in bt.groupby("wd")}
            row["by_sesi"] = {k: tstats(g) for k, g in bt.groupby("sesi")}
            row["by_month"] = {BULAN[k - 1]: tstats(g) for k, g in bt.groupby(bt.time.dt.month)}
        res["fam"][fam] = row
    # statistik seluruh periode per kombinasi (untuk melihat seberapa banyak yang untung)
    res["combos"] = [dict(fam=k[0], params=dict(k[1]), **{x: tstats(t)[x] for x in ("n", "exp", "total", "t", "pf")})
                     for k, t in trades.items() if len(t) >= MIN_TRADES]
    rnd = [tstats(E.simulate(df, E.s_random(df, 1.5, 1.5, s))) for s in range(10)]
    res["random_exp"] = float(np.mean([r["exp"] for r in rnd]))
    res["df_index"] = (df.index[0], df.index[-1])
    return res


def main():
    m1 = load("m1")
    m15 = m1.resample("15min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    A = calendar_stats(m15)
    print("=== A. SIKLUS KALENDER XAUUSD", A["period"], "dibagi di", A["split"])
    for k in ("hour", "weekday", "wd_sesi"):
        x = A[k]
        print(f"\n[{k}] ambang |t| Bonferroni = {x['crit']}, persistensi paruh1 vs paruh2 (Spearman) = {x['persist']:.2f}, signifikan: {x['signif']}")
        t = pd.DataFrame(x["rows"])[["key", "mean_bp", "t", "pos", "h1_bp", "h2_bp", "vol", "n"]]
        print(t.round(2).to_string(index=False))
    print("\n[bulan]", [(r["key"], r["n"], None if r["mean"] is None else round(r["mean"] * 100, 2), r["pos"]) for r in A["month"]["rows"]])
    print("\nrange M15 median per jam ($):", {k: round(v, 2) for k, v in A["range_hour"].items()})

    bars = E.to_m2(m1[m1.index >= "2017-01-01"].reset_index(), 2)
    B = strategy_cycles(bars, 2)
    print("\n=== B. STRATEGI M5 + KALENDER", B["period"], "uji mulai", B["test_from"], "ATR M5 median $%.2f" % B["atr_med"], "acak exp $%.3f" % B["random_exp"])
    for fam, row in B["fam"].items():
        print(f"\n{fam}")
        for v in ("base", "hari", "sesi", "volreg", "jadwal_hari", "jadwal_sesi"):
            s = row[v]
            if not s.get("n"):
                print(f"   {v:12s} tidak ada trade"); continue
            print(f"   {v:12s} n={s['n']:5d} win={s['win']:.2f} exp=${s['exp']:+.3f} PF={s['pf'] or 0:.2f} total=${s['total']:+8.1f} t={s['t'] or 0:+.2f} maxDD=${s['maxdd']:.0f} skip={s['skip_weeks']} IS-gain={s['is_gain']}")
        if "by_wd" in row:
            print("   per hari (base OOS):", {k: (v["n"], round(v["exp"], 2), round(v["t"] or 0, 2)) for k, v in row["by_wd"].items()})
            print("   per sesi (base OOS):", {k: (v["n"], round(v["exp"], 2), round(v["t"] or 0, 2)) for k, v in row["by_sesi"].items()})
    pd.to_pickle((A, B), ROOT / "data_cache" / "cycles_result.pkl")
    return A, B


if __name__ == "__main__":
    main()
