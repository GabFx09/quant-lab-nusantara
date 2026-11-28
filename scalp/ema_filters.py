"""Filter konfirmasi untuk sinyal EMA 9/21 cross (+EMA200) di XAUUSD.
Entry: open bar berikutnya (BUY di ask). Exit: cross berlawanan (open bar berikutnya), tanpa SL/TP,
supaya yang diukur murni kualitas sinyal. Biaya = spread akun. Hasil per 0,01 lot (1 ons).
Juga diukur 'jalan': harga bergerak >= 1 ATR searah sebelum >= 1 ATR melawan."""
import sys
import numpy as np
import pandas as pd

m1 = pd.read_pickle(r"C:\users\gabri\file-quantitative-trade\data_cache\xau_m1_mt5.pkl")
m1 = m1.set_index(pd.to_datetime(m1["time"]))
m1 = m1[m1.index >= "2017-06-01"]
SPREAD_MIN = 0.168


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy(copy=True)


def bars(rule):
    b = m1.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last",
                               "tick_volume": "sum", "spread": "max"}).dropna(subset=["open"])
    return b


def adx(h, l, c, n=14):
    up, dn = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0])
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum.reduce([h - l, abs(h - pc), abs(l - pc)])
    rma = lambda x: pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    a = rma(tr)
    pdi, ndi = 100 * rma(pdm) / a, 100 * rma(ndm) / a
    dx = 100 * abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-9)
    return rma(dx), a


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    g = pd.Series(np.maximum(d, 0)).ewm(alpha=1 / n, adjust=False).mean()
    L = pd.Series(np.maximum(-d, 0)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + g / L.replace(0, 1e-9))).to_numpy()


def study(rule, htf_rule):
    b = bars(rule)
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    v = b["tick_volume"].to_numpy().astype(float)
    spr = np.maximum(b["spread"].to_numpy() * 0.001, SPREAD_MIN)
    f, s, t = ema(c, 9), ema(c, 21), ema(c, 200)
    ad, at = adx(h, l, c)
    rs = rsi(c)
    hour = b.index.hour.to_numpy()
    rng = np.maximum(h - l, 1e-9)
    clpos = (c - l) / rng                     # posisi close dalam lilin (1 = di high)
    body = abs(c - o) / rng
    vavg = pd.Series(v).rolling(20).mean().shift(1).to_numpy()
    slope200 = t - np.roll(t, 10)
    # bias TF atas: harga > EMA21 > EMA50 di TF atas, memakai bar TF atas yang SUDAH tutup
    hb = bars(htf_rule)
    hc = hb["close"].to_numpy()
    he21, he50 = ema(hc, 21), ema(hc, 50)
    hbias = np.where((hc > he21) & (he21 > he50), 1, np.where((hc < he21) & (he21 < he50), -1, 0))
    hser = pd.Series(hbias, index=hb.index + pd.Timedelta(htf_rule)).reindex(b.index + pd.Timedelta(rule), method="ffill")
    htf = np.nan_to_num(hser.to_numpy())

    n = len(c)
    cross = np.zeros(n, int)
    cross[1:] = np.where((f[:-1] <= s[:-1]) & (f[1:] > s[1:]), 1, np.where((f[:-1] >= s[:-1]) & (f[1:] < s[1:]), -1, 0))
    cross[:250] = 0
    base = cross * (np.sign(c - t) == cross)          # EMA200 searah

    filters = {
        "A. EMA 9/21 saja": cross != 0,
        "B. + EMA200 (dasar)": base != 0,
        "C. B + ADX>20": (base != 0) & (ad > 20),
        "D. B + ADX>25": (base != 0) & (ad > 25),
        "E. B + EMA200 miring searah": (base != 0) & (np.sign(slope200) == base),
        "F. B + RSI searah (>50 buy)": (base != 0) & (np.sign(rs - 50) == base),
        "G. B + close kuat (70% ujung lilin)": (base != 0) & np.where(base > 0, clpos >= 0.7, clpos <= 0.3),
        "H. B + body >= 50%": (base != 0) & (body >= 0.5) & (np.sign(c - o) == base),
        "I. B + volume > rata2 20": (base != 0) & (v > vavg),
        "J. B + bias TF atas searah": (base != 0) & (htf == base),
        "K. B + sesi London/NY 07-20 UTC": (base != 0) & (hour >= 7) & (hour < 20),
        "L. B + tidak terlalu jauh (<1 ATR dari EMA21)": (base != 0) & (abs(c - s) < at),
        "M. J + ADX>20": (base != 0) & (htf == base) & (ad > 20),
        "N. J + K": (base != 0) & (htf == base) & (hour >= 7) & (hour < 20),
    }
    print(f"\n=== XAUUSD {rule} (bias TF atas = {htf_rule}), 2017-06 s/d 2026-11, per 0,01 lot ===")
    print(f"{'filter':46s} {'trade':>6s} {'win%':>5s} {'jalan%':>6s} {'PF':>5s} {'total$':>7s} {'DD$':>6s} {'t':>5s} {'paruh1$':>8s} {'paruh2$':>8s}")
    mid = b.index[len(b) // 2]
    for name, ok in filters.items():
        res, runs = [], []
        i = 0
        while i < n - 2:
            if ok[i]:
                side = int(np.sign(cross[i]))
                e = o[i + 1] + (spr[i + 1] if side > 0 else 0)
                # 'jalan': 1 ATR searah lebih dulu daripada 1 ATR melawan (dalam 50 bar)
                A, hit = at[i], 0
                for k in range(i + 1, min(n, i + 51)):
                    fav = (h[k] - e) if side > 0 else (e - (l[k] + spr[k]))
                    adv = (e - l[k]) if side > 0 else ((h[k] + spr[k]) - e)
                    if adv >= A: hit = 0; break
                    if fav >= A: hit = 1; break
                runs.append(hit)
                j = i + 1
                while j < n - 1 and cross[j] != -side:
                    j += 1
                x = o[j + 1] if j + 1 < n else c[-1]
                pnl = (x - e) if side > 0 else (e - (x + spr[min(j + 1, n - 1)]))
                res.append((b.index[i], pnl))
                i = j            # posisi ditutup di cross berlawanan; sinyal itu bisa jadi entry baru
                continue
            i += 1
        r = pd.Series([p for _, p in res], index=[d for d, _ in res])
        if len(r) < 20:
            print(f"{name:46s} terlalu sedikit trade"); continue
        w, L = r[r > 0].sum(), -r[r < 0].sum()
        eq = r.cumsum()
        print(f"{name:46s} {len(r):6d} {100*(r>0).mean():5.1f} {100*np.mean(runs):6.1f} {w/L:5.2f} {r.sum():7.0f}"
              f" {(eq-eq.cummax()).min():6.0f} {r.mean()/r.std()*np.sqrt(len(r)):5.2f}"
              f" {r[r.index < mid].sum():8.0f} {r[r.index >= mid].sum():8.0f}")


study("15min", "1h")
study("1h", "4h")
