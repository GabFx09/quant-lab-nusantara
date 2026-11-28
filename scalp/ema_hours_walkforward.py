"""Forward test (walk-forward) filter jam/sesi EMA cross H1.
Tiap tahun Y: pilih sesi HANYA dari trade sebelum Y (expanding window), lalu terapkan ke trade tahun Y.
Tahun uji tidak pernah dipakai untuk memilih. Dibandingkan dengan 'ambil semua trade' di tahun yang sama."""
import sys, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade\scalp")
from ema_cross_hours import trades, SESI

def sess(h):
    for nm, rg in SESI.items():
        if h in rg: return nm

def pf(x):
    L = -x[x < 0].sum(); return x[x > 0].sum() / L if L else np.nan

RULES = {
  "buang 1 sesi terburuk": lambda tr: [s for s in SESI if s != tr.groupby("sess").ret.mean().idxmin()],
  "hanya sesi rata2 > 0": lambda tr: [s for s, m in tr.groupby("sess").ret.mean().items() if m > 0],
  "hanya 2 sesi terbaik": lambda tr: list(tr.groupby("sess").ret.mean().nlargest(2).index),
}
FIXED = {"tanpa London 07-12 (ide kemarin)": [s for s in SESI if s != "London 07-12"],
         "hanya London+NY 12-16 (ide kemarin)": ["London+NY 12-16"]}
CASES = [("XAUUSD", "ema_cross", {}), ("XAUUSD", "ema_smart", {"fails": 2}),
         ("ETHUSD", "ema_cross", {}), ("ETHUSD", "ema_smart", {"fails": 3, "max_atr": 1e9}),
         ("BTCUSD", "ema_cross", {}), ("US30", "ema_cross", {}), ("USTEC", "ema_cross", {}), ("US500", "ema_cross", {})]
summary = []
for sym, st, p in CASES:
    t = trades(sym, st, p); t["sess"] = [sess(h) for h in t.index.hour]
    years = sorted(set(t.index.year))
    test_years = [y for y in years if (t.index.year < y).sum() >= 300]   # minimal 300 trade riwayat untuk memilih
    res = {"semua trade": []} | {k: [] for k in RULES} | {k: [] for k in FIXED}
    for y in test_years:
        past, now = t[t.index.year < y], t[t.index.year == y]
        res["semua trade"].append(now.ret)
        for k, fn in RULES.items():
            res[k].append(now.ret[now.sess.isin(fn(past))])
        for k, keep in FIXED.items():
            res[k].append(now.ret[now.sess.isin(keep)])
    print(f"\n=== {sym} H1 {st} {p or ''} | tahun uji {test_years[0]}–{test_years[-1]} (out-of-sample)")
    base = pd.concat(res["semua trade"])
    for k, v in res.items():
        x = pd.concat(v)
        yr = [s.sum() * 100 for s in v]
        beat = sum(a.sum() > b.sum() for a, b in zip(v, res["semua trade"])) if k != "semua trade" else None
        print(f"  {k:36s} n={len(x):4d} win {100*(x>0).mean():5.1f}% PF {pf(x):4.2f} total {x.sum()*100:+7.1f}% "
              f"rata2 {x.mean()*100:+.3f}% | per tahun: " + " ".join(f"{a:+.0f}" for a in yr) +
              (f" | lebih baik di {beat}/{len(v)} tahun" if beat is not None else ""))
        summary.append((sym, st, k, pf(x), x.sum() * 100, beat, len(v)))
print("\nRINGKAS: aturan jam vs semua trade (PF out-of-sample)")
for sym, st, k, a, tot, beat, ny in summary:
    if k == "semua trade": base_pf, base_tot = a, tot; print(f"{sym} {st}: semua PF {a:.2f} total {tot:+.0f}%"); continue
    print(f"   {k:36s} PF {a:4.2f} ({a-base_pf:+.2f}) total {tot:+6.0f}% ({tot-base_tot:+.0f}) menang {beat}/{ny} th")
