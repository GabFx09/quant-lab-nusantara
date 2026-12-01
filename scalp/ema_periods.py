"""Periode EMA terbaik? Grid cepat x lambat x tren, EMA cross biasa & EMA smart, di beberapa pair H1/H4.
Yang dinilai bukan titik terbaik, tapi: (1) area sekitar 9/21/200, (2) kedua paruh data, (3) walk-forward:
tiap tahun periode dipilih HANYA dari tahun-tahun sebelumnya, dibandingkan dengan 9/21/200 tetap.
Biaya: spread historis per bar + swap Exness (tarif hari ini). Data berhenti 28 Nov 2026 (forward test tidak disentuh)."""
import sys, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
from terminal import data, quant
FAST, SLOW, TREND = (5, 7, 9, 12, 15, 20), (21, 30, 40, 50, 75, 100), (100, 200, 300, 400)
COMBOS = [(f, s, t) for f in FAST for s in SLOW for t in TREND if f < s and s < t]
SYMS = sys.argv[1].split(",") if len(sys.argv) > 1 else ["XAUUSD", "ETHUSD", "BTCUSD", "XAGUSD", "USTEC", "EURUSD", "GBPUSD", "USDJPY"]
BASE = (9, 21, 200)


def sig(d, E, a, f, s, t, smart=None, long_only=False):
    """Sama dengan quant.pos_ema_cross / pos_ema_smart, tapi hanya melompat di bar cross (dicek di selftest)."""
    c, o, fe, se, te = d.close.values, d.open.values, E[f], E[s], E[t]
    up = np.r_[False, (fe[:-1] <= se[:-1]) & (fe[1:] > se[1:])]
    dn = np.r_[False, (fe[:-1] >= se[:-1]) & (fe[1:] < se[1:])]
    pos, cur, last, streak, sh = np.zeros(len(c)), 0, 0, 0, None
    for i in np.flatnonzero(up | dn):
        g = 1 if up[i] else -1
        pos[last:i] = cur; last = i
        if smart:
            if sh is not None: streak = streak + 1 if (c[i] - sh[1]) * sh[0] < 0 else 0
            sh = (g, o[i + 1]) if i + 1 < len(c) else None
        elif i < t: continue
        if cur == -g: cur = 0
        ok = i >= t and (c[i] - te[i]) * g > 0 and not (long_only and g < 0)
        if ok and smart: ok = abs(c[i] - se[i]) < (smart["max_atr"] or 1e9) * a[i] and streak >= smart["fails"]
        if cur == 0 and ok: cur = g
    pos[last:] = cur
    return pos


def sh(x):
    return x.mean() / x.std() if x.std() > 0 else 0.0


tests = 0
for sym in SYMS:
    for tf in ("H1", "H4"):
        try:
            d, src = quant._load(sym, tf, 60000)
        except Exception as e:
            print(sym, tf, "dilewati:", e); continue
        if not src.startswith("MT5"): print(sym, tf, "dilewati: bukan MT5"); continue
        d = d[d.index < "2026-11-28"]
        sp, py = data.spec(sym), quant.bars_per_year(d.index)
        E = {n: quant.ema(d.close, n).values for n in set(FAST + SLOW + TREND)}
        a = quant.atr(d).values
        st = quant.smart_setup(sym, tf)[0]
        assert (sig(d, E, a, *BASE) == quant.pos_ema_cross(d, *BASE)).all()
        assert (sig(d, E, a, *BASE, smart=st) == quant.pos_ema_smart(d, *BASE, fails=st["fails"], max_atr=st["max_atr"] or 1e9)).all()
        print(f"\n### {sym} {tf}  {str(d.index[0])[:10]} - {str(d.index[-1])[:10]}  ({len(d)} bar)", flush=True)
        variants = [("cross", {}), ("smart", {"smart": st})] + ([("cross long", {"long_only": True})] if sym in ("XAUUSD", "BTCUSD", "ETHUSD") else [])
        for name, kw in variants:
            R, T = {}, {}
            for k in COMBOS:
                p = sig(d, E, a, *k, **kw)
                R[k] = quant._net_returns(d, p, tf, sp)[0].values
                T[k] = int(((p != 0) & (np.r_[0, p[:-1]] != p)).sum())
            tests += len(COMBOS)
            n, h = len(d), len(d) // 2
            row = {k: (sh(r) * py ** .5, sh(r) * n ** .5, sh(r[:h]) * py ** .5, sh(r[h:]) * py ** .5) for k, r in R.items()}
            S = np.array([row[k][0] for k in COMBOS])
            best = max(COMBOS, key=lambda k: row[k][0])
            # terbaik yang dipilih dari paruh 1 saja, lalu dilihat di paruh 2
            b1 = max(COMBOS, key=lambda k: row[k][2])
            # walk-forward tahunan (min. 3 tahun latihan)
            yr = d.index.year.values; ys = sorted(set(yr)); wf, bs, pick = [], [], []
            for y in ys[3:]:
                tr = yr < y; k = max(COMBOS, key=lambda k: sh(R[k][tr])); pick.append(f"{str(y)[2:]}:{k[0]}/{k[1]}/{k[2]}")
                wf.append(R[k][yr == y]); bs.append(R[BASE][yr == y])
            f = lambda k: f"{k[0]}/{k[1]}/{k[2]}: Sharpe {row[k][0]:.2f} t {row[k][1]:.2f} [paruh {row[k][2]:.2f}/{row[k][3]:.2f}] n={T[k]}"
            rk = sorted(COMBOS, key=lambda k: -row[k][0]).index(BASE) + 1
            near = [k for k in COMBOS if k[0] in (7, 9, 12) and k[1] in (21, 30) and k[2] in (100, 200, 300)]
            print(f"[{name}] positif {np.mean(S > 0):.0%}, kedua paruh positif {np.mean([row[k][2] > 0 and row[k][3] > 0 for k in COMBOS]):.0%}, median {np.median(S):.2f}; tetangga 9/21/200 median {np.median([row[k][0] for k in near]):.2f} min {min(row[k][0] for k in near):.2f}")
            print(f"   sekarang  {f(BASE)}  peringkat {rk}/{len(COMBOS)}")
            for k in sorted(COMBOS, key=lambda k: -row[k][0])[:3]: print(f"   teratas   {f(k)}")
            rmax = lambda s: np.corrcoef([row[k][2] for k in COMBOS], [row[k][3] for k in COMBOS])[0, 1]
            print(f"   dipilih di paruh 1: {b1[0]}/{b1[1]}/{b1[2]} {row[b1][2]:.2f} -> paruh 2 {row[b1][3]:.2f}; 9/21/200 paruh 2 {row[BASE][3]:.2f}; korelasi peringkat paruh1-2 {rmax(0):.2f}")
            if wf:
                w, b = np.concatenate(wf), np.concatenate(bs)
                print(f"   walk-forward {ys[3]}-{ys[-1]}: pilih ulang Sharpe {sh(w) * py ** .5:.2f} total {np.prod(1 + w) - 1:+.0%} | 9/21/200 tetap {sh(b) * py ** .5:.2f} total {np.prod(1 + b) - 1:+.0%} | {' '.join(pick)}", flush=True)
print("\nJumlah uji:", tests)
