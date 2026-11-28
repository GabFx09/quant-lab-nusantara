"""Baca laporan Strategy Tester MT5 (.htm) -> ringkasan + daftar deal."""
import re
import sys
from io import StringIO
from pathlib import Path

import pandas as pd

KEYS = ["Total Net Profit", "Gross Profit", "Gross Loss", "Profit Factor", "Expected Payoff", "Recovery Factor",
        "Sharpe Ratio", "Balance Drawdown Maximal", "Equity Drawdown Maximal", "Total Trades",
        "Profit Trades (% of total)", "Loss Trades (% of total)", "Largest profit trade", "Largest loss trade",
        "Average profit trade", "Average loss trade", "Bars", "Ticks", "History Quality", "Initial Deposit"]


def read(path):
    raw = Path(path).read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "ignore")
    plain = re.sub(r"<[^>]+>", "|", text)
    plain = re.sub(r"\|\s*\|+", "|", plain)
    out = {}
    for k in KEYS:
        m = re.search(re.escape(k) + r":\|([^|]+)", plain)
        if m:
            out[k] = m.group(1).strip()
    deals = None
    try:
        tables = pd.read_html(StringIO(text))
        for t in tables:
            flat = t.astype(str)
            for i in range(len(flat)):
                row = list(flat.iloc[i])
                if "Deal" in row and "Profit" in row and "Direction" in row:
                    d = t.iloc[i + 1:].copy()
                    d.columns = row
                    d = d[d["Direction"].isin(["in", "out", "in/out"])]
                    for c in ("Profit", "Swap", "Commission"):
                        d[c] = pd.to_numeric(d[c].astype(str).str.replace(" ", ""), errors="coerce")
                    d["Time"] = pd.to_datetime(d["Time"], errors="coerce")
                    deals = d
                    break
            if deals is not None:
                break
    except Exception as e:  # noqa: BLE001
        print("deal table gagal dibaca:", e)
    return out, deals


if __name__ == "__main__":
    for p in sys.argv[1:]:
        s, d = read(p)
        print(Path(p).name, s)
        if d is not None:
            closed = d[d.Direction.isin(["out", "in/out"])]
            pnl = closed.Profit + closed.Swap.fillna(0) + closed.Commission.fillna(0)
            print("  deal tutup:", len(closed), "total", round(pnl.sum(), 2))
            print("  per tahun:", pnl.groupby(closed.Time.dt.year).sum().round(0).to_dict())
