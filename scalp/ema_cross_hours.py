"""Apakah ada jam tertentu di mana sinyal EMA 9/21 cross (H1) lebih sering benar / lebih untung?
Setiap trade dikelompokkan menurut jam bar sinyal (waktu server Exness = UTC). Return per trade sudah
dipotong spread + swap (mesin Quant Lab). Uji: t per jam, ambang Bonferroni, dan konsistensi 2 paruh data."""
import sys, warnings; warnings.filterwarnings("ignore")
from statistics import NormalDist
import numpy as np, pandas as pd
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade\scalp")
from terminal import quant, data
from clean_start import clean_start

def trades(sym, strat, params):
    d, _ = quant._load(sym, "H1", 60000, clean_start(sym, "H1"))
    pos = quant.STRATEGIES[strat][1](d, **params)
    _, sp_pct, swap, _, _ = quant._net_returns(d, pos, "H1", data.spec(sym))
    c, out, cur, i0 = d.close.values, [], 0, None
    for i in range(len(pos)):
        if pos[i] != cur:
            if cur != 0:      # sama dengan quant.backtest; tidak ikut menghitung bar trade berikutnya saat berbalik arah
                out.append((d.index[i0], cur, cur * (c[i] / c[i0] - 1) - (sp_pct[i0] + sp_pct[i]) / 2 + swap[i0 + 1:i + 1].sum()))
            cur, i0 = pos[i], i
    return pd.DataFrame(out, columns=["t", "side", "ret"]).set_index("t")

SESI = {"Asia 00-07": range(0, 7), "London 07-12": range(7, 12), "London+NY 12-16": range(12, 16),
        "NY 16-21": range(16, 21), "Tutup 21-24": range(21, 24)}
thr = NormalDist().inv_cdf(1 - 0.05 / 2 / 24)
CASES = [("XAUUSD", "ema_cross", {}), ("XAUUSD", "ema_smart", {"fails": 2}),
         ("ETHUSD", "ema_cross", {}), ("ETHUSD", "ema_smart", {"fails": 3, "max_atr": 1e9}),
         ("BTCUSD", "ema_cross", {}), ("US30", "ema_cross", {}), ("USTEC", "ema_cross", {}), ("US500", "ema_cross", {})]
if __name__ == "__main__":
  for sym, st, p in CASES:
      t = trades(sym, st, p)
      mid = t.index[len(t) // 2]
      base = t.ret.mean()
      print(f"\n=== {sym} H1 {st} {p or ''} | {len(t)} trade, win {100*(t.ret>0).mean():.1f}%, rata2 {base*100:+.3f}%/trade | ambang Bonferroni t={thr:.2f}")
      print(f"  {'jam':>3s} {'n':>4s} {'win%':>5s} {'rata2%':>7s} {'PF':>5s} {'t vs rata2':>10s} {'paruh1%':>8s} {'paruh2%':>8s}")
      h = t.index.hour
      for k in range(24):
          x = t.ret[h == k]
          if len(x) < 15: continue
          w, L = x[x > 0].sum(), -x[x < 0].sum()
          tt = (x.mean() - base) / x.std() * np.sqrt(len(x))
          a, b = x[x.index < mid].mean(), x[x.index >= mid].mean()
          flag = " <== SIGNIFIKAN" if abs(tt) > thr else (" *" if a > base and b > base and tt > 1.5 else "")
          print(f"  {k:3d} {len(x):4d} {100*(x>0).mean():5.1f} {x.mean()*100:+7.3f} {w/L if L else 9:5.2f} {tt:10.2f} {a*100:+8.3f} {b*100:+8.3f}{flag}")
      print("  -- per sesi (UTC) --")
      for nm, rg in SESI.items():
          x = t.ret[np.isin(h, list(rg))]
          w, L = x[x > 0].sum(), -x[x < 0].sum()
          a, b = x[x.index < mid].mean(), x[x.index >= mid].mean()
          print(f"  {nm:16s} n={len(x):4d} win {100*(x>0).mean():5.1f}% rata2 {x.mean()*100:+.3f}% PF {w/L if L else 9:4.2f} t {(x.mean()-base)/x.std()*np.sqrt(len(x)):5.2f} paruh {a*100:+.3f}/{b*100:+.3f}")
