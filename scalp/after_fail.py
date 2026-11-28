"""Masuk hanya setelah 1 atau 2 sinyal EMA cross sebelumnya GAGAL.
Setiap sinyal dihitung sebagai 'trade bayangan' (entry open bar berikutnya, exit di cross berlawanan,
dipotong spread). Gagal = trade bayangan rugi. Karena exit = cross berlawanan = sinyal berikutnya,
hasil trade bayangan sebelumnya SUDAH diketahui saat sinyal baru muncul (tidak ada look-ahead).
Per 0,01 lot XAUUSD."""
import numpy as np
import pandas as pd

m1 = pd.read_pickle(r"C:\users\gabri\file-quantitative-trade\data_cache\xau_m1_mt5.pkl")
m1 = m1.set_index(pd.to_datetime(m1["time"]))
m1 = m1[m1.index >= "2017-06-01"]


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy(copy=True)


def atr(h, l, c, n=14):
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum.reduce([h - l, abs(h - pc), abs(l - pc)])
    return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def shadow(rule, filt):
    b = m1.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last",
                               "spread": "max"}).dropna(subset=["open"])
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    spr = np.maximum(b["spread"].to_numpy() * 0.001, 0.168)
    f, s, t = ema(c, 9), ema(c, 21), ema(c, 200)
    a = atr(h, l, c)
    n = len(c)
    cross = np.zeros(n, int)
    cross[1:] = np.where((f[:-1] <= s[:-1]) & (f[1:] > s[1:]), 1, np.where((f[:-1] >= s[:-1]) & (f[1:] < s[1:]), -1, 0))
    cross[:250] = 0
    idx = np.flatnonzero(cross)
    rows = []
    for q, i in enumerate(idx):
        side = cross[i]
        j = idx[q + 1] if q + 1 < len(idx) else n - 2
        e = o[i + 1] + (spr[i + 1] if side > 0 else 0)
        x = o[j + 1]
        pnl = (x - e) if side > 0 else (e - (x + spr[j + 1]))
        ok200 = np.sign(c[i] - t[i]) == side
        okL = abs(c[i] - s[i]) < a[i]
        rows.append((b.index[i], side, pnl, ok200, okL))
    d = pd.DataFrame(rows, columns=["t", "side", "pnl", "ok200", "okL"]).set_index("t")
    # semua cross (tanpa filter) = urutan bayangan; gagal = pnl < 0
    d["fail"] = d["pnl"] < 0
    d["fail1"] = d["fail"].shift(1, fill_value=False)
    d["fail2"] = d["fail1"] & d["fail"].shift(2, fill_value=False)
    d["fail3"] = d["fail2"] & d["fail"].shift(3, fill_value=False)
    d["win1"] = ~d["fail"].shift(1, fill_value=True)
    if filt == "200":
        d = d[d.ok200]
    elif filt == "200+L":
        d = d[d.ok200 & d.okL]
    return d


def line(name, r, mid):
    if len(r) < 20:
        print(f"  {name:40s} terlalu sedikit ({len(r)})"); return
    w, L = r[r > 0].sum(), -r[r < 0].sum()
    eq = r.cumsum()
    print(f"  {name:40s} {len(r):6d} {100*(r>0).mean():5.1f} {w/L:5.2f} {r.sum():7.0f} {(eq-eq.cummax()).min():6.0f}"
          f" {r.mean()/r.std()*np.sqrt(len(r)):5.2f} {r[r.index<mid].sum():8.0f} {r[r.index>=mid].sum():8.0f}")


for rule in ["15min", "1h"]:
    for filt in ["semua", "200", "200+L"]:
        d = shadow(rule, filt)
        mid = pd.Timestamp("2022-03-01")
        label = {"semua": "EMA 9/21 saja", "200": "+ EMA200", "200+L": "+ EMA200 + jangan kejar"}[filt]
        print(f"\n=== XAUUSD {rule} | {label} ===")
        print(f"  {'masuk kapan':40s} {'trade':>6s} {'win%':>5s} {'PF':>5s} {'total$':>7s} {'DD$':>6s} {'t':>5s} {'<2022-03':>8s} {'>=2022-03':>8s}")
        line("setiap sinyal", d.pnl, mid)
        line("setelah 1 sinyal gagal", d.pnl[d.fail1], mid)
        line("setelah 2 sinyal gagal beruntun", d.pnl[d.fail2], mid)
        line("setelah 3 sinyal gagal beruntun", d.pnl[d.fail3], mid)
        line("setelah 1 sinyal berhasil (pembanding)", d.pnl[d.win1], mid)
