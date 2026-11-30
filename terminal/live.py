"""Aliran harga realtime (Server-Sent Events) dari MT5 — hanya membaca tick dan candle, tidak ada order.

Satu koneksi per tab browser. MT5 dibaca tiap POLL detik; data hanya dikirim bila ada tick baru.
"""
import json
import time

from . import data

POLL = 0.15
MAX_BARS, MAX_QUOTES = 8, 40


def parse(q):
    """(daftar (simbol, tf), daftar simbol) dari query; entri tidak valid dibuang."""
    def ok(s):
        return 0 < len(s) <= 20 and s.replace(".", "").isalnum()
    bars = []
    for x in q.get("bars", [""])[0].upper().split(","):
        s, _, tf = x.partition(":")
        if ok(s) and tf in data.TF_MIN and (s, tf) not in bars:
            bars.append((s, tf))
    quotes = [s for s in q.get("quotes", [""])[0].upper().split(",") if ok(s)]
    return bars[:MAX_BARS], list(dict.fromkeys(quotes))[:MAX_QUOTES]


def snapshot(m, bars, quotes, seen):
    """Perubahan sejak pemanggilan sebelumnya. seen: simbol -> penanda tick terakhir (diubah di tempat)."""
    out = {}
    for s in dict.fromkeys([b[0] for b in bars] + quotes):
        with data._lock:
            if s not in seen:
                seen[s] = None if m.symbol_select(s, True) else False
            if seen[s] is False:              # simbol tidak ada di MT5
                continue
            t = m.symbol_info_tick(s)
            if t is None or t.bid <= 0 or (t.time_msc, t.bid, t.ask) == seen[s]:
                continue
            seen[s] = (t.time_msc, t.bid, t.ask)
            out.setdefault("q", {})[s] = [t.bid, t.ask, int(t.time_msc)]
            for sym, tf in bars:
                if sym != s:
                    continue
                r = m.copy_rates_from_pos(s, getattr(m, "TIMEFRAME_" + tf), 0, 3)
                if r is not None and len(r):
                    out.setdefault("b", {})[f"{s}:{tf}"] = [
                        [int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]),
                         float(x["tick_volume"])] for x in r]
    return out


def stream(q, write):
    """Kirim terus sampai write() gagal (browser menutup koneksi)."""
    bars, quotes = parse(q)
    seen, beat, was = {}, 0.0, None
    while True:
        m = data.mt5()
        msg = {"mt5": m is not None}
        if m is not None:
            if was is not True:
                seen.clear()                  # baru tersambung: kirim semua
            msg.update(snapshot(m, bars, quotes, seen))
        now = time.time()
        if len(msg) > 1 or (m is not None) != was or now - beat > 3:
            write(f"data: {json.dumps(msg, allow_nan=False)}\n\n".encode())
            beat = now
        was = m is not None
        time.sleep(POLL if m is not None else 2)
