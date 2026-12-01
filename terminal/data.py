"""Sumber data pasar: MT5 Exness (hanya membaca), Binance publik, Yahoo Finance.

Modul ini TIDAK PERNAH mengirim order. Fungsi MT5 yang dipakai hanya: initialize, symbol_select,
fungsi baca di mt5proc.READ_ONLY.
"""
import threading
import time

import numpy as np
import pandas as pd
import requests

from . import mt5proc

MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"
TF_MIN = {"M2": 2, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240, "D1": 1440}
BINANCE = {"BTCUSD": "BTCUSDT", "ETHUSD": "ETHUSDT", "SOLUSD": "SOLUSDT", "XRPUSD": "XRPUSDT",
           "BNBUSD": "BNBUSDT", "DOGEUSD": "DOGEUSDT", "ADAUSD": "ADAUSDT"}
YAHOO = {"BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD", "SOLUSD": "SOL-USD", "XRPUSD": "XRP-USD", "XAUUSD": "GC=F", "XAGUSD": "SI=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
         "USDJPY": "JPY=X", "AUDUSD": "AUDUSD=X", "USOIL": "CL=F", "US500": "^GSPC", "USTEC": "^NDX"}
# cadangan spesifikasi kontrak bila MT5 tidak tersedia
FALLBACK_SPEC = {"XAUUSD": 100, "XAGUSD": 5000, "BTCUSD": 1, "ETHUSD": 1, "EURUSD": 100000,
                 "GBPUSD": 100000, "AUDUSD": 100000, "USDJPY": 100000}

WATCHLIST = ["XAUUSD", "BTCUSD", "ETHUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "USOIL", "US500", "USTEC"]
GLOBAL = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "Dow Jones": "^DJI", "IHSG": "^JKSE", "Nikkei 225": "^N225",
          "Hang Seng": "^HSI", "DAX": "^GDAXI", "FTSE 100": "^FTSE", "Dolar (DXY)": "DX-Y.NYB", "VIX": "^VIX",
          "Minyak WTI": "CL=F", "Emas (futures)": "GC=F", "US 10Y yield": "^TNX", "USD/IDR": "IDR=X"}

_lock = threading.RLock()
_ylock = threading.Lock()   # yfinance.download tidak aman dipanggil paralel
_mt5 = None          # klien MT5 setelah berhasil initialize
_mt5_ok = 0.0        # terakhir dipastikan hidup
_mt5_tried = False   # percobaan sambung pertama sudah selesai
_mt5_busy, _mt5_done, _clock = threading.Event(), threading.Event(), threading.Lock()
_mt5_err = None
_mt5_retry = 0.0     # waktu paling cepat mencoba initialize lagi
_binance_ok = True
_cache = {}


def cached(key, ttl, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    for k, v in list(_cache.items()):          # buang yang kedaluwarsa, supaya memori tidak terus naik
        if now - v[0] > v[2] + 60:
            _cache.pop(k, None)
    _cache[key] = (now, val, ttl)
    return val


# ------------------------------------------------------------------ MT5
def mt5():
    """Klien MT5 (proses terpisah, lihat mt5proc) yang sudah tersambung, atau None. Tidak pernah membekukan server."""
    global _mt5_err, _mt5_ok
    m = _mt5
    if m is not None:
        if m.alive() and time.time() - _mt5_ok < 1:
            return m
        if not _lock.acquire(timeout=5):       # panggilan lain sedang menggantung: pakai sumber cadangan dulu
            return None
        try:
            if _mt5 is m and m.terminal_info() is not None:
                _mt5_ok = time.time()
                return m
            _mt5_err = "MT5 ditutup"
        except Exception as e:
            _mt5_err = str(e)
        finally:
            _lock.release()
        _drop(m)
    with _clock:
        if _mt5 is None and not _mt5_busy.is_set() and time.time() >= _mt5_retry:
            _mt5_busy.set()
            _mt5_done.clear()
            threading.Thread(target=_connect, daemon=True).start()
    if not _mt5_tried:
        _mt5_done.wait(8)                      # hanya sambungan pertama yang ditunggu sebentar
    return _mt5


def _drop(m):
    global _mt5
    with _clock:
        if _mt5 is m:
            _mt5 = None
    m.close()


def _connect():
    global _mt5, _mt5_err, _mt5_retry, _mt5_ok, _mt5_tried
    c = None
    try:
        c = mt5proc.Client()
        if c.initialize(path=MT5_PATH, timeout=60000):
            _mt5_ok = time.time()
            _mt5, _mt5_err = c, None
        else:
            _mt5_err = str(c.last_error())
    except Exception as e:                     # paket tidak ada / terminal tidak terpasang / tidak menjawab
        _mt5_err = str(e)
    if _mt5 is None:
        _mt5_retry = time.time() + 60          # jangan mencoba terus-menerus
        if c is not None:
            c.close()
    _mt5_tried = True
    _mt5_busy.clear()
    _mt5_done.set()


def mt5_status():
    m = mt5()
    if m is None:
        return {"connected": False, "error": _mt5_err}
    with _lock:
        a = m.account_info()
        t = m.terminal_info()
    return {"connected": True, "server": a.server if a else None, "currency": a.currency if a else None,
            "balance": a.balance if a else None, "equity": a.equity if a else None,
            "real": bool(a and a.trade_mode == 2), "trade_allowed": bool(t and t.trade_allowed)}


def spec(symbol):
    m = mt5()
    if m is not None:
        with _lock:
            if m.symbol_select(symbol, True):
                i = m.symbol_info(symbol)
                if i is not None:
                    return {"source": "MT5", "digits": i.digits, "point": i.point,
                            "contract": i.trade_contract_size, "tick_size": i.trade_tick_size,
                            "tick_value": i.trade_tick_value, "min_lot": i.volume_min, "lot_step": i.volume_step,
                            "max_lot": i.volume_max, "swap_long": i.swap_long, "swap_short": i.swap_short,
                            "swap_mode": i.swap_mode, "spread_pts": i.spread, "currency_profit": i.currency_profit}
    c = FALLBACK_SPEC.get(symbol, 1)
    return {"source": "perkiraan", "digits": 2, "point": 0.01, "contract": c, "tick_size": 0.01,
            "tick_value": 0.01 * c, "min_lot": 0.01, "lot_step": 0.01, "max_lot": 100, "swap_long": 0,
            "swap_short": 0, "swap_mode": 0, "spread_pts": 0, "currency_profit": "USD"}


def _mt5_rates(symbol, tf, n):
    m = mt5()
    if m is None:
        return None
    tfc = {"M2": m.TIMEFRAME_M2, "M5": m.TIMEFRAME_M5, "M15": m.TIMEFRAME_M15, "M30": m.TIMEFRAME_M30, "H1": m.TIMEFRAME_H1,
           "H4": m.TIMEFRAME_H4, "D1": m.TIMEFRAME_D1}[tf]
    with _lock:
        if not m.symbol_select(symbol, True):
            return None
        info = m.symbol_info(symbol)
        r = m.copy_rates_from_pos(symbol, tfc, 0, n)
    if r is None or len(r) < 10:
        return None
    d = pd.DataFrame(r)
    d["time"] = pd.to_datetime(d.time, unit="s")
    d["spread_px"] = d.spread * info.point
    d = d.rename(columns={"tick_volume": "volume"})
    return d.set_index("time")[["open", "high", "low", "close", "volume", "spread_px"]]


def _binance_rates(symbol, tf, n):
    global _binance_ok
    pair = BINANCE.get(symbol)
    if not pair or not _binance_ok:
        return None
    iv = {"M2": None, "M5": "5m", "M15": "15m", "M30": "30m", "H1": "1h", "H4": "4h", "D1": "1d"}[tf]
    if iv is None:
        return None
    rows, end = [], None
    while len(rows) < n:
        p = {"symbol": pair, "interval": iv, "limit": min(1000, n - len(rows))}
        if end:
            p["endTime"] = end
        try:
            js = requests.get("https://api.binance.com/api/v3/klines", params=p, timeout=8).json()
        except (requests.RequestException, ValueError):
            _binance_ok = False      # mis. diblokir ISP; pakai Yahoo
            return None
        if not isinstance(js, list) or not js:
            break
        rows = js + rows
        end = js[0][0] - 1
        if len(js) < p["limit"]:
            break
    if not rows:
        return None
    d = pd.DataFrame([r[:6] for r in rows], columns=["time", "open", "high", "low", "close", "volume"])
    d["time"] = pd.to_datetime(d.time, unit="ms")
    d = d.set_index("time").astype(float)
    d["spread_px"] = np.nan
    return d[~d.index.duplicated()]


def _yahoo_rates(ticker, tf, n):
    import yfinance as yf
    iv = {"M2": "2m", "M5": "5m", "M15": "15m", "M30": "30m", "H1": "60m", "H4": "60m", "D1": "1d"}[tf]
    period = {"2m": "60d", "5m": "60d", "15m": "60d", "30m": "60d", "60m": "730d", "1d": "max"}[iv]
    with _ylock:
        d = yf.download(ticker, period=period, interval=iv, progress=False, auto_adjust=False)
    if d is None or d.empty:
        return None
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
    d.index = pd.to_datetime(d.index)
    if d.index.tz is not None:
        d.index = d.index.tz_convert("UTC").tz_localize(None)
    if tf == "H4":
        d = d.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                  "volume": "sum"}).dropna()
    d["spread_px"] = np.nan
    return d.tail(n)


def rates(symbol, tf="H1", n=1500):
    """OHLC terbaru. Urutan sumber: MT5 -> Binance -> Yahoo. Mengembalikan (DataFrame, nama_sumber)."""
    def load():
        d = _binance_rates(symbol, tf, n)
        if d is not None:
            return d, "Binance"
        d = _yahoo_rates(YAHOO.get(symbol, symbol), tf, n)
        if d is not None:
            return d, "Yahoo Finance (tidak resmi, bisa tertunda)"
        raise ValueError(f"Data {symbol} {tf} tidak tersedia")
    def mt5_first():
        try:
            d = _mt5_rates(symbol, tf, n)
        except mt5proc.Down:
            d = None
        return (d, "MT5 Exness") if d is not None else None
    # MT5 lokal murah dibaca (realtime); Binance/Yahoo tetap disimpan 20 detik
    hit = cached(("rates_mt5", symbol, tf, n), 1 if n <= 2000 else 300, mt5_first)
    return hit or cached(("rates", symbol, tf, n), 20 if n <= 2000 else 300, load)


def quote(symbol):
    m = mt5()
    if m is not None:
        with _lock:
            if m.symbol_select(symbol, True):
                t = m.symbol_info_tick(symbol)
                if t is not None and t.bid > 0:
                    return {"bid": t.bid, "ask": t.ask, "last": (t.bid + t.ask) / 2, "time": int(t.time),
                            "source": "MT5"}
    d, src = rates(symbol, "M15", 50)
    p = float(d.close.iloc[-1])
    return {"bid": p, "ask": p, "last": p, "time": int(d.index[-1].timestamp()), "source": src}


def watchlist_quotes(symbols=WATCHLIST):
    out = []
    for s in symbols:
        try:
            d, src = rates(s, "D1", 30)
            q = quote(s)
            prev = float(d.close.iloc[-2])
            last = q["last"]
            spread = q["ask"] - q["bid"]
            out.append({"symbol": s, "bid": q["bid"], "ask": q["ask"], "last": last, "spread": spread,
                        "chg_pct": (last / prev - 1) * 100, "high": float(d.high.iloc[-1]),
                        "low": float(d.low.iloc[-1]), "spark": [float(x) for x in d.close.tail(20)],
                        "source": q["source"]})
        except Exception as e:
            out.append({"symbol": s, "error": str(e)})
    return out


def global_markets():
    def load():
        import yfinance as yf
        tick = list(GLOBAL.values())
        with _ylock:
            d = yf.download(tick, period="10d", interval="1d", progress=False, auto_adjust=False, group_by="ticker")
        out = []
        for name, t in GLOBAL.items():
            try:
                c = d[t]["Close"].dropna()
                out.append({"name": name, "ticker": t, "last": float(c.iloc[-1]),
                            "chg_pct": float((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                            "chg5_pct": float((c.iloc[-1] / c.iloc[-6] - 1) * 100) if len(c) > 5 else None})
            except Exception:
                out.append({"name": name, "ticker": t, "error": "tidak tersedia"})
        return out
    return cached("global", 120, load)


# ------------------------------------------------------------------ movers & akun (hanya baca)
def symbols():
    """Daftar simbol untuk pilihan di UI: Market Watch MT5 + watchlist, dan semua simbol MT5."""
    def load():
        m = mt5()
        if m is None:
            return {"market_watch": list(WATCHLIST), "all": list(dict.fromkeys(list(WATCHLIST) + list(YAHOO)))}
        with _lock:
            allv = m.symbols_get() or []
        mw = [s.name for s in allv if s.visible]
        return {"market_watch": list(dict.fromkeys(list(WATCHLIST) + mw)),
                "all": sorted({s.name for s in allv} | set(WATCHLIST))}
    return cached("symbols", 600, load)


def movers(limit=80):
    """Perubahan harian semua simbol di Market Watch MT5 (atau watchlist bila MT5 tidak tersambung)."""
    def load():
        m = mt5()
        syms = WATCHLIST
        if m is not None:
            with _lock:
                allv = m.symbols_get() or []
            syms = [s.name for s in allv if s.visible][:limit] or WATCHLIST
        out = []
        for s in syms:
            try:
                d = _mt5_rates(s, "D1", 25) if m is not None else rates(s, "D1", 25)[0]
                if d is None or len(d) < 3:
                    continue
                c = d.close
                out.append({"symbol": s, "last": float(c.iloc[-1]), "chg_pct": float((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                            "chg5_pct": float((c.iloc[-1] / c.iloc[-6] - 1) * 100) if len(c) > 5 else None,
                            "range_pct": float((d.high.iloc[-1] - d.low.iloc[-1]) / c.iloc[-2] * 100),
                            "vol20": float(c.pct_change().tail(20).std() * 100)})
            except Exception:
                continue
        return out
    return cached("movers", 60, load)


def account(days=90):
    """Posisi terbuka & riwayat deal dari akun MT5 — HANYA MEMBACA, tidak ada order."""
    m = mt5()
    if m is None:
        return {"connected": False, "error": _mt5_err}
    from datetime import datetime, timedelta
    with _lock:
        a = m.account_info()
        pos = m.positions_get() or []
        deals = m.history_deals_get(datetime.now() - timedelta(days=days), datetime.now() + timedelta(days=1)) or []
    P = [{"ticket": p.ticket, "symbol": p.symbol, "side": "BUY" if p.type == 0 else "SELL", "lot": p.volume,
          "open": p.price_open, "price": p.price_current, "sl": p.sl, "tp": p.tp, "swap": p.swap,
          "profit": p.profit, "time": int(p.time)} for p in pos]
    D = [{"ticket": d.ticket, "position": d.position_id, "symbol": d.symbol, "type": d.type, "entry": d.entry,
          "lot": d.volume, "price": d.price, "profit": d.profit, "commission": d.commission, "swap": d.swap,
          "fee": getattr(d, "fee", 0.0), "time": int(d.time), "comment": d.comment} for d in deals]
    return {"connected": True, "login_type": "REAL" if a and a.trade_mode == 2 else "DEMO",
            "balance": a.balance if a else None, "equity": a.equity if a else None, "margin": a.margin if a else None,
            "free_margin": a.margin_free if a else None, "leverage": a.leverage if a else None,
            "currency": a.currency if a else None, "positions": P, "deals": D}
