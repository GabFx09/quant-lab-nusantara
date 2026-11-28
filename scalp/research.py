"""Walk-forward mingguan untuk strategi scalping XAUUSD M2.

Setiap minggu uji: pilih parameter terbaik per keluarga dari TRAIN_W minggu sebelumnya
(total PnL, minimal MIN_TRADES trade). Jika terbaiknya pun rugi di data latih -> minggu itu tidak trading.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import engine as E

ROOT = Path(__file__).resolve().parent.parent
TRAIN_W = 4
MIN_TRADES = 15


def load_m1():
    f = ROOT / "data_cache" / "xau_m1_mt5.pkl"
    m1 = pd.read_pickle(f)
    m1["time"] = pd.to_datetime(m1["time"])
    return m1


def tstats(t):
    if t is None or len(t) == 0:
        return dict(n=0)
    p = t.pnl
    w, ls = p[p > 0], p[p <= 0]
    eq = p.cumsum()
    daily = p.groupby(t.time.dt.normalize()).sum()
    return dict(
        n=int(len(t)), win=float((p > 0).mean()), avg_win=float(w.mean()) if len(w) else 0.0,
        avg_loss=float(ls.mean()) if len(ls) else 0.0, exp=float(p.mean()), expR=float(t.R.mean()),
        pf=float(w.sum() / -ls.sum()) if ls.sum() < 0 else None, total=float(p.sum()),
        maxdd=float((eq - eq.cummax()).min()), days=int(len(daily)),
        sharpe_d=float(daily.mean() / daily.std() * np.sqrt(252)) if daily.std() > 0 else None,
        t=float(p.mean() / p.std() * np.sqrt(len(p))) if p.std() > 0 else None,
        tp=float((t.why == "TP").mean()), sl=float((t.why == "SL").mean()),
    )


def walk_forward(trades, weeks, families=None):
    """trades: dict (fam, params) -> DataFrame. Mengembalikan trade OOS + log pilihan."""
    keys = [k for k in trades if families is None or k[0] in families]
    oos, log = [], []
    for wi in range(TRAIN_W, len(weeks) - 1):
        tr0, tr1, te1 = weeks[wi - TRAIN_W], weeks[wi], weeks[wi + 1]
        best, best_pnl = None, 0.0
        for k in keys:
            t = trades[k]
            if not len(t):
                continue
            m = (t.time >= tr0) & (t.time < tr1)
            if m.sum() < MIN_TRADES:
                continue
            s = t.pnl[m].sum()
            if s > best_pnl:
                best, best_pnl = k, s
        if best is None:
            log.append(dict(week=str(tr1.date()), pick=None))
            continue
        t = trades[best]
        sel = t[(t.time >= tr1) & (t.time < te1)]
        oos.append(sel.assign(family=best[0]))
        log.append(dict(week=str(tr1.date()), pick=best[0], params=dict(best[1]), train=best_pnl,
                        test=float(sel.pnl.sum()), n=int(len(sel))))
    t = pd.concat(oos, ignore_index=True) if oos else pd.DataFrame(columns=["pnl", "R", "time", "why"])
    return t, log


def run(slip=E.SLIP, spread=E.SPREAD, verbose=True):
    m1 = load_m1()
    df = E.features(E.to_m2(m1))
    trades = E.all_trades(df, spread, slip)
    weeks = list(pd.date_range(df.index[0].normalize() - pd.Timedelta(days=df.index[0].weekday()),
                               df.index[-1] + pd.Timedelta(days=7), freq="W-MON"))
    out = {"fam": {}, "meta": dict(start=str(df.index[0]), end=str(df.index[-1]), bars=len(df),
                                   atr_med=float(df.atr.median()), spread=spread, slip=slip,
                                   train_w=TRAIN_W, test_from=str(weeks[TRAIN_W].date()))}
    test_from = weeks[TRAIN_W]
    for fam in E.FAMILIES:
        t, log = walk_forward(trades, weeks, {fam})
        # in-sample terbaik di seluruh periode (untuk menunjukkan gap overfitting)
        cand = {k: v for k, v in trades.items() if k[0] == fam and len(v) >= MIN_TRADES}
        kbest = max(cand, key=lambda k: cand[k].pnl.sum()) if cand else None
        ins = tstats(cand[kbest]) if kbest else dict(n=0)
        allp = [tstats(v[v.time >= test_from]) for v in cand.values()]
        out["fam"][fam] = dict(oos=tstats(t), log=log, insample_best=ins,
                               insample_params=dict(kbest[1]) if kbest else None,
                               share_profitable=float(np.mean([a.get("total", 0) > 0 for a in allp])) if allp else None,
                               trades=t)
    t_all, log_all = walk_forward(trades, weeks)
    out["all"] = dict(oos=tstats(t_all), log=log_all, trades=t_all)
    rnd = [tstats(E.simulate(df, E.s_random(df, 1.5, 1.5, s), spread, slip)) for s in range(20)]
    out["random"] = dict(exp=float(np.mean([r["exp"] for r in rnd])), win=float(np.mean([r["win"] for r in rnd])),
                         n=float(np.mean([r["n"] for r in rnd])))
    out["df"] = df
    if verbose:
        print(f"data {df.index[0]} .. {df.index[-1]}, {len(df)} bar M2, ATR median ${df.atr.median():.2f}, "
              f"uji mulai {test_from.date()}, spread {spread}, slip {slip}")
        for fam, r in out["fam"].items():
            o, i = r["oos"], r["insample_best"]
            print(f"{fam:18s} OOS n={o.get('n',0):4d} win={o.get('win',0):.2f} exp=${o.get('exp',0):+.3f} "
                  f"PF={o.get('pf') or 0:.2f} total=${o.get('total',0):+.1f}  | IS-best total=${i.get('total',0):+.1f} "
                  f"PF={i.get('pf') or 0:.2f} | kombinasi untung di periode uji {r['share_profitable']:.0%}")
        o = out["all"]["oos"]
        print(f"{'PILIH TERBAIK':18s} OOS n={o.get('n',0):4d} win={o.get('win',0):.2f} exp=${o.get('exp',0):+.3f} PF={o.get('pf') or 0:.2f} total=${o.get('total',0):+.1f}")
        print("acak:", out["random"])
    return out


if __name__ == "__main__":
    run(slip=float(sys.argv[1]) if len(sys.argv) > 1 else E.SLIP)
    json  # noqa
