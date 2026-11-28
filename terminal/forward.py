"""Forward test EMA smart (paper, hanya baca data; tidak ada order).
Sinyal dihitung ulang dari candle H1 MT5 yang SUDAH selesai, jadi komputer boleh mati; saat dibuka lagi sinyal
yang terlewat ikut terhitung. Setelan & tanggal mulai DIBEKUKAN di sini: jangan diubah setelah melihat hasil,
karena itu menghapus arti forward test. Masuk/keluar = open bar sesudah sinyal, potong spread dan swap."""
import numpy as np
import pandas as pd

from . import data, quant

CUTOFF = pd.Timestamp("2026-11-29")       # UTC = jam server; riset memakai data sampai 28 Nov 2026
TF, BARS = "H1", 60000
SETUPS = [   # base_from = awal data H1 yang padat (sebelum itu XAUUSD berisi bar harian)
    {"symbol": "XAUUSD", "fails": 2, "max_atr": 1.0, "base_from": "2017-03-01"},
    {"symbol": "ETHUSD", "fails": 3, "max_atr": None, "base_from": "2020-02-01"},
]


def trades(d, pos, sp):
    """Trade dari deret posisi; pos[i] diputuskan di close bar i, dieksekusi di open bar i+1."""
    o, c = d.open.values, d.close.values
    s = (d.spread_px / d.close).where(d.spread_px > 0)
    sp_pct = s.fillna(s.median()).fillna(0.0002).values
    frac = data.TF_MIN[TF] / 60 / 24
    rate = {1: sp["swap_long"], -1: sp["swap_short"]} if sp["swap_mode"] == 1 else {1: 0, -1: 0}
    out, cur, i0 = [], 0, None

    def add(x, bar, is_open):
        side = int(cur)
        ret = (side * (x / o[i0 + 1] - 1) - (sp_pct[i0 + 1] + sp_pct[bar]) / 2
               + rate[side] * sp["point"] / o[i0 + 1] * frac * (bar - i0 - 1))
        out.append({"signal": d.index[i0], "side": side, "entry": float(o[i0 + 1]), "exit": float(x),
                    "exit_time": None if is_open else str(d.index[bar]), "bars": int(bar - i0 - 1),
                    "ret": float(ret), "open": is_open})

    for i in range(len(pos) - 1):          # sinyal di bar terakhir belum punya open bar berikutnya
        if pos[i] != cur:
            if cur:
                add(o[i + 1], i + 1, False)
            cur, i0 = pos[i], i
    if cur:
        add(c[-1], len(pos) - 1, True)
    return out


def summary(tr):
    x = np.array([t["ret"] for t in tr if not t["open"]])
    if not len(x):
        return {"n": 0}
    loss = -x[x < 0].sum()
    return {"n": len(x), "winrate": float((x > 0).mean()), "avg": float(x.mean()), "total": float(x.sum()),
            "pf": float(x[x > 0].sum() / loss) if loss else None, "std": float(x.std(ddof=1)) if len(x) > 1 else None}


def run():
    res = []
    for st in SETUPS:
        r = {"symbol": st["symbol"], "tf": TF, "fails": st["fails"], "max_atr": st["max_atr"]}
        try:
            d, src = data.rates(st["symbol"], TF, BARS)
            if not src.startswith("MT5"):
                raise ValueError("Forward test hanya memakai data MT5; buka MT5 lalu ulangi")
            now = pd.Timestamp.now("UTC").tz_localize(None)
            d = d[(d.index >= pd.Timestamp(st["base_from"])) & (d.index + pd.Timedelta(hours=1) <= now)]
            pos = quant.pos_ema_smart(d, fails=st["fails"], max_atr=st["max_atr"] or 1e9)
            tr = trades(d, pos, data.spec(st["symbol"]))
            base = [t for t in tr if t["signal"] < CUTOFF and not t["open"] and pd.Timestamp(t["exit_time"]) < CUTOFF]
            fwd = [t for t in tr if t["signal"] >= CUTOFF]
            b, w = summary(base), summary(fwd)
            days = (CUTOFF - d.index[0]).days
            r.update({"base": b, "fwd": w, "base_from": str(d.index[0]), "last_bar": str(d.index[-1]),
                      "per_month": b["n"] / days * 30.44 if b["n"] else None,
                      # seberapa jauh rata-rata forward dari backtest, dalam standard error
                      "z": (w["avg"] - b["avg"]) / (b["std"] / np.sqrt(w["n"])) if w["n"] and b.get("std") else None,
                      "trades": [{**t, "signal": str(t["signal"])} for t in reversed(fwd)]})
        except Exception as e:
            r["error"] = str(e)
        res.append(r)
    return {"cutoff": str(CUTOFF.date()), "rows": res}
