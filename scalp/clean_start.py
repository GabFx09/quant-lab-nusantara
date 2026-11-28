"""Riwayat MT5 'H1/H4' lama sering berisi bar HARIAN (mis. XAUUSD 2014 s.d. 2017). Cari tanggal mulai data yang padat."""
import sys
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
from terminal import quant


def clean_start(sym, tf):
    d, _ = quant._load(sym, tf, 60000)
    m = d.groupby(d.index.to_period("M")).size()
    sparse = m[:-1][m[:-1] < 0.5 * m.median()]       # bulan berjalan (terakhir) diabaikan
    per = (sparse.index[-1] + 1) if len(sparse) else m.index[0]
    return str(per.start_time.date())
