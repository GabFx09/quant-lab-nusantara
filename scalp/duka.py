"""Unduh candle 1 menit XAUUSD (bid & ask) dari datafeed publik Dukascopy.

Format file harian: LZMA, record 24 byte big-endian:
  uint32 detik-sejak-00:00 UTC, uint32 open, close, low, high (harga x 1000), float32 volume.
"""
import lzma
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data_cache" / "duka"
URL = "https://datafeed.dukascopy.com/datafeed/{sym}/{y}/{m:02d}/{d:02d}/{side}_candles_min_1.bi5"
SCALE = 1000.0
REC = struct.Struct(">IIIIIf")


def fetch_day(sym, day, side):
    url = URL.format(sym=sym, y=day.year, m=day.month - 1, d=day.day, side=side)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
            if not raw:
                return None
            buf = lzma.decompress(raw)
            n = len(buf) // REC.size
            a = np.frombuffer(buf[: n * REC.size], dtype=np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"),
                                                                  ("l", ">u4"), ("h", ">u4"), ("v", ">f4")]))
            base = pd.Timestamp(day)
            return pd.DataFrame({
                "time": base + pd.to_timedelta(a["t"].astype(np.int64), unit="s"),
                "o": a["o"] / SCALE, "h": a["h"] / SCALE, "l": a["l"] / SCALE, "c": a["c"] / SCALE,
                "v": a["v"].astype(float)})
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 * (attempt + 1))
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return None


def download_month(sym, y, m):
    f = OUT / f"{sym}_{y}{m:02d}.parquet.pkl"
    today = date.today()
    current = (y, m) == (today.year, today.month)
    if f.exists() and not current:
        return pd.read_pickle(f)
    days = [date(y, m, 1) + timedelta(d) for d in range(31)]
    days = [d for d in days if d.month == m and d < today and d.weekday() != 5]   # Sabtu tutup
    frames = []
    with ThreadPoolExecutor(8) as ex:
        bids = list(ex.map(lambda d: fetch_day(sym, d, "BID"), days))
        asks = list(ex.map(lambda d: fetch_day(sym, d, "ASK"), days))
    for b, a in zip(bids, asks):
        if b is None or a is None or b.empty:
            continue
        x = b.merge(a[["time", "o", "h", "l", "c"]], on="time", suffixes=("", "_a"))
        x = x[x.v > 0]                                    # buang menit tanpa transaksi (pasar tutup)
        frames.append(x)
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


def load(sym="XAUUSD", start="2019-01", end=None):
    end = pd.Period(end or date.today().strftime("%Y-%m"), "M")
    out = []
    for p in pd.period_range(start, end, freq="M"):
        df = download_month(sym, p.year, p.month)
        print(f"  {sym} {p}: {len(df)} menit", flush=True)
        out.append(df)
    df = pd.concat(out, ignore_index=True).drop_duplicates("time").set_index("time").sort_index()
    return df


if __name__ == "__main__":
    load(start=sys.argv[1] if len(sys.argv) > 1 else "2019-01")
