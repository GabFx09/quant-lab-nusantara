"""Quant Lab Terminal — server lokal (hanya 127.0.0.1). Jalankan: python -m terminal.server"""
import faulthandler
import http.client
import json
import logging
import logging.handlers
import math
import mimetypes
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import data, deep, feeds, forward, live, notify, perf, quant, store

HOST, PORT = "127.0.0.1", 8765
PORT_TRIES = 20   # port dipakai aplikasi lain -> coba port berikutnya
PORT_FILE = Path(__file__).resolve().parent.parent / "data_cache" / "terminal_port.txt"
LOG_FILE = PORT_FILE.with_name("terminal.log")      # kapan server mulai/berhenti dan galatnya
STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("quantlab")


def _clean(x):
    """NaN/inf -> None dan tipe numpy -> Python, supaya JSON selalu valid (mis. data Yahoo yang kosong)."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        try:
            return _clean(x.item())
        except (ValueError, TypeError):
            return str(x)
    return x


def _num(q, k, default=None, cast=float):
    v = q.get(k, [None])[0]
    if v in (None, ""):
        return default
    return cast(v)


def _syms(q, default, cap=20):
    s = q.get("symbols", [""])[0]
    out = [x.strip().upper() for x in s.split(",") if x.strip()] if s else list(default)
    return [x for x in out if x.replace(".", "").replace("^", "").replace("=", "").replace("-", "").isalnum()][:cap]


def _sym(q):
    s = q.get("symbol", ["XAUUSD"])[0].upper()
    if not s.replace(".", "").isalnum() or len(s) > 20:
        raise ValueError("Simbol tidak valid")
    return s


def _tf(q, default="H1"):
    t = q.get("tf", [default])[0].upper()
    if t not in data.TF_MIN:
        raise ValueError("Timeframe tidak valid")
    return t


def _wl():
    v = store.kv_get("watchlist")
    return v.split(",") if v else list(data.WATCHLIST)


def api_get(path, q):
    if path == "/api/status":
        return {"mt5": data.mt5_status(), "watchlist": _wl()}
    if path == "/api/symbols":
        return {**data.symbols(), "equity": feeds.EQ_LIST}
    if path == "/api/watchlist":
        return data.watchlist_quotes(_syms(q, _wl()))
    if path == "/api/global":
        return data.global_markets()
    if path == "/api/chart":
        sig = q.get("sig", ["ema_cross"])[0]
        return quant.chart(_sym(q), _tf(q), min(_num(q, "n", 800, int), 5000), _num(q, "fast", 9, int),
                           _num(q, "slow", 21, int), _num(q, "trend", 200, int),
                           sig if sig in quant.CHART_SIGNALS else "ema_cross", min(_num(q, "sma", 200, int), 1000))
    if path == "/api/scan":
        tfs = [t for t in q.get("tfs", ["H1,H4,D1"])[0].upper().split(",") if t in data.TF_MIN][:4] or ["H1", "H4", "D1"]
        return quant.scan(_syms(q, data.WATCHLIST, cap=150), tfs)
    if path == "/api/forward":
        return forward.run()
    if path == "/api/notify":
        return notify.status()
    if path == "/api/drawings":
        return store.drawings_get(_sym(q))
    if path == "/api/spec":
        return data.spec(_sym(q))
    if path == "/api/strategies":
        return {k: v[0] for k, v in quant.STRATEGIES.items()}
    if path == "/api/analytics":
        return quant.analytics(_syms(q, ["XAUUSD", "BTCUSD", "ETHUSD", "EURUSD", "US500"]), _num(q, "days", 365, int))
    if path == "/api/news":
        return feeds.news(q.get("q", [""])[0][:50])
    if path == "/api/calendar":
        return feeds.calendar()
    if path == "/api/macro":
        return feeds.macro(q.get("id", ["DGS10"])[0])
    if path == "/api/macro_summary":
        return feeds.macro_summary()
    if path == "/api/equity":
        return feeds.equity(q.get("ticker", ["AAPL"])[0])
    if path == "/api/journal":
        return store.journal_list()
    if path == "/api/paper":
        return store.paper_state()
    if path == "/api/movers":
        return data.movers()
    if path == "/api/account":
        return data.account(_num(q, "days", 30, int))
    if path == "/api/alerts":
        return store.alerts_check()
    if path == "/api/optimize":
        return quant.optimize(_sym(q), _tf(q, "H4"), _num(q, "bars", 20000, int), trend=_num(q, "trend", 200, int),
                              start=_date(q))
    if path == "/api/deep":
        stp = q.get("step", [""])[0]
        return data.cached(("deep", _sym(q), q.get("tf", ["5"])[0], q.get("hours", ["4"])[0], stp), 0.9,
                           lambda: deep.deepchart(_sym(q), _num(q, "tf", 5, int), _num(q, "hours", 4, float),
                                                  float(stp) if stp else None))
    if path == "/api/rank":
        return quant.rank_state()
    if path == "/api/perf":
        return perf.performance(_num(q, "days", 365, int))
    if path == "/api/cs":
        return perf.currency_strength(_tf(q, "D1"))
    if path == "/api/seasonality":
        return quant.seasonality(_sym(q), _num(q, "bars", 80000, int), start=_date(q))
    raise KeyError(path)


def _size(b):
    v = float(b.get("size") or 1)
    if not 0.01 <= v <= 5:
        raise ValueError("Ukuran posisi harus 0,01–5 x modal")
    return v


def _date(q):
    v = q.get("start", [""])[0]
    if v and not (len(v) == 10 and v[4] == "-" and v[7] == "-" and v.replace("-", "").isdigit()):
        raise ValueError("Tanggal harus YYYY-MM-DD")
    return v or None


def api_post(path, b):
    if path == "/api/backtest":
        params = {k: (int(v) if float(v).is_integer() else float(v)) for k, v in (b.get("params") or {}).items()
                  if k in ("fast", "slow", "trend", "n", "lo", "hi", "max_atr", "fails", "adx_min")}
        if "long_only" in (b.get("params") or {}):
            params["long_only"] = bool(b["params"]["long_only"])
        if b.get("strategy") not in quant.STRATEGIES:
            raise ValueError("Strategi tidak dikenal")
        cost = b.get("cost_pct")
        return quant.backtest(_sym({"symbol": [b.get("symbol", "BTCUSD")]}), _tf({"tf": [b.get("tf", "H4")]}),
                              b["strategy"], params, int(min(b.get("bars", 20000), 100000)),
                              None if cost in (None, "") else float(cost), float(b.get("slip_pct") or 0),
                              bool(b.get("use_swap", True)), _date({"start": [b.get("start") or ""]}), _size(b))
    if path == "/api/risk":
        return quant.risk_calc(_sym({"symbol": [b["symbol"]]}), float(b["balance"]), float(b["risk_pct"]),
                               float(b["entry"]), float(b["stop"]), float(b["target"]) if b.get("target") else None)
    if path == "/api/journal/add":
        store.journal_add(b)
        return store.journal_list()
    if path == "/api/journal/delete":
        store.journal_delete(b["id"])
        return store.journal_list()
    if path == "/api/paper/open":
        store.paper_open(_sym({"symbol": [b["symbol"]]}), b["side"], b["lot"], b.get("sl") or None,
                         b.get("tp") or None, str(b.get("note", ""))[:200])
        return store.paper_state()
    if path == "/api/paper/close":
        store.paper_close(b["id"])
        return store.paper_state()
    if path == "/api/rank/start":
        syms = [_sym({"symbol": [x]}) for x in (b.get("symbols") or [])][:40]
        tfs = [_tf({"tf": [x]}) for x in (b.get("tfs") or ["H1", "H4", "D1"])]
        if not syms:
            raise ValueError("Isi simbol")
        return quant.rank_run(syms, tfs, _date({"start": [b.get("start") or ""]}), _size(b))
    if path == "/api/montecarlo":
        return perf.montecarlo(float(b["winrate"]) / 100, float(b["rr"]), float(b["risk_pct"]), int(b.get("n_trades", 200)),
                               int(b.get("n_sims", 5000)), float(b.get("start", 1000)), float(b.get("ruin_pct", 50)),
                               compounding=bool(b.get("compounding", True)))
    if path == "/api/portfolio":
        syms = [x for x in (_sym({"symbol": [s_]}) for s_ in (b.get("symbols") or [])[:12])]
        if b.get("strategy") not in quant.STRATEGIES:
            raise ValueError("Strategi tidak dikenal")
        params = {k: v for k, v in (b.get("params") or {}).items() if k in ("fast", "slow", "trend", "n", "lo", "long_only", "max_atr", "fails", "adx_min")}
        return quant.portfolio(syms, _tf({"tf": [b.get("tf", "H4")]}), b["strategy"], params,
                               _date({"start": [b.get("start") or ""]}), use_swap=bool(b.get("use_swap", True)), size=_size(b))
    if path == "/api/watchlist/set":
        syms = [_sym({"symbol": [s_]}) for s_ in (b.get("symbols") or [])][:30]
        store.kv_set("watchlist", ",".join(syms))
        return {"watchlist": syms}
    if path == "/api/notify/token":
        return notify.set_token(b.get("token"))
    if path == "/api/notify/chats":
        return notify.chats()
    if path == "/api/notify/chat":
        return notify.set_chat(b.get("id"))
    if path == "/api/notify/options":
        return notify.set_options(b)
    if path == "/api/notify/test":
        return notify.test()
    if path == "/api/notify/clear":
        return notify.clear()
    if path == "/api/drawings/set":
        return store.drawings_set(_sym({"symbol": [b["symbol"]]}), b.get("items"), b.get("pip"))
    if path == "/api/journal/import":
        return store.journal_import_mt5()
    if path == "/api/alerts/add":
        lvl = b.get("level")
        store.alert_add(_sym({"symbol": [b["symbol"]]}), b.get("kind"), float(lvl) if lvl not in (None, "") else None,
                        _tf({"tf": [b.get("tf", "H4")]}), str(b.get("note", "")))
        return store.alerts_check()
    if path == "/api/alerts/delete":
        store.alert_delete(b["id"])
        return store.alerts_check()
    if path == "/api/paper/reset":
        store.paper_reset()
        return store.paper_state()
    raise KeyError(path)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _host_ok(self):
        # tolak DNS-rebinding: hanya terima Host localhost
        h = (self.headers.get("Host") or "").split(":")[0]
        return h in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(_clean(body), default=str, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _run(self, fn, *args):
        try:
            self._send(200, fn(*args))
        except KeyError as e:
            self._send(404, {"error": f"tidak ditemukan: {e}"})
        except OSError as e:                   # browser memutus, atau MT5/internet gagal
            log.warning("%s: %r", self.path.split("?")[0], e)
            if not isinstance(e, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
                self._send(400, {"error": str(e)})
        except Exception as e:
            log.exception("galat %s", self.path.split("?")[0])
            self._send(400, {"error": str(e)})

    def _stream(self, q):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

        def write(b):
            self.wfile.write(b)
            self.wfile.flush()
        try:
            live.stream(q, write)
        except OSError:                       # tab ditutup / pindah halaman
            pass

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "host ditolak"})
        u = urlparse(self.path)
        if u.path == "/api/stream":
            return self._stream(parse_qs(u.query))
        if u.path.startswith("/api/"):
            return self._run(api_get, u.path, parse_qs(u.query))
        p = (STATIC / ("index.html" if u.path in ("/", "") else u.path.lstrip("/"))).resolve()
        if STATIC not in p.parents and p != STATIC / "index.html" or not p.is_file():
            return self._send(404, b"not found", "text/plain")
        self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")

    def do_POST(self):
        if not self._host_ok() or (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return self._send(403, {"error": "ditolak"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            b = json.loads(self.rfile.read(min(n, 1_000_000)) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "JSON tidak valid"})
        self._run(api_post, urlparse(self.path).path, b)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False   # di Windows mencegah 2 server di port yang sama
    daemon_threads = True
    request_queue_size = 128      # bawaan 5: saat server sibuk sebentar saja koneksi ditolak (seolah server mati)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            log.exception("galat koneksi")

    def server_bind(self):
        # Windows: tanpa ini server lain (mis. `python -m http.server`) bisa ikut menempel di port kita
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _saved_port():
    try:
        return int(PORT_FILE.read_text())
    except (OSError, ValueError):
        return None


def _is_ours(port):
    """True bila yang mendengarkan di port itu memang Quant Lab Terminal."""
    c = http.client.HTTPConnection(HOST, port, timeout=3)
    try:
        c.connect()
    except TimeoutError:
        return _saved_port() == port
    except OSError:
        return False
    try:
        c.request("GET", "/")
        return b"<title>Quant Lab Terminal</title>" in c.getresponse().read(4096)
    except TimeoutError:
        # mt5.initialize membekukan proses (sampai ~60 dtk) bila MT5 tidak menjawab -> andalkan catatan port
        return _saved_port() == port
    except (OSError, http.client.HTTPException):
        return False
    finally:
        c.close()


def _print_mt5():
    st = data.mt5_status()
    print("MT5:", "tersambung (hanya baca data)" if st["connected"] else f"tidak tersambung — pakai Binance/Yahoo ({st['error']})")


def _already(port):
    print(f"Terminal sudah berjalan. Buka http://{HOST}:{port}/")
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://{HOST}:{port}/")


def _listening(port):
    try:
        socket.create_connection((HOST, port), timeout=3).close()
        return True
    except TimeoutError:
        return True
    except OSError:
        return False


def _bind(p):
    """Server di port p, atau None bila port dipakai. Sisa koneksi server yang baru mati ditunggu sebentar."""
    for _ in range(10):
        try:
            return Server((HOST, p), H)
        except OSError:
            if _listening(p):
                return None
            time.sleep(1)


def _log_start():
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=500_000, backupCount=1, encoding="utf-8", delay=True)
        h.setFormatter(logging.Formatter("%(asctime)s [%(process)d] %(message)s"))
        log.addHandler(h)
        faulthandler.enable(open(LOG_FILE.with_name("terminal_crash.log"), "a"))     # crash di pustaka C
    except OSError:
        pass
    log.setLevel(logging.INFO)
    threading.excepthook = lambda a: log.error("thread mati", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))

    def beat():                          # komputer tidur / proses beku terlihat sebagai jeda
        t = time.time()
        while True:
            time.sleep(5)
            n = time.time()
            if n - t > 15:
                log.warning("server tidak berjalan %.0f detik (komputer tidur atau macet)", n - t - 5)
            t = n
    threading.Thread(target=beat, daemon=True).start()


def main():
    port = PORT
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    saved = _saved_port()
    if "--port" not in sys.argv and saved and saved != port and _is_ours(saved):
        return _already(saved)
    for p in range(port, min(port + PORT_TRIES, 65536)):
        srv = _bind(p)
        if srv:
            break
        if _is_ours(p):
            return _already(p)
        print(f"Port {p} dipakai aplikasi lain, mencoba port berikutnya...")
    else:
        print(f"Tidak ada port kosong mulai dari {port}. Coba: python -m terminal.server --port 8800")
        return
    try:
        PORT_FILE.parent.mkdir(parents=True, exist_ok=True)
        PORT_FILE.write_text(str(p))
    except OSError:
        pass
    url = f"http://{HOST}:{p}/"
    print(f"Quant Lab Terminal berjalan di {url}  (Ctrl+C untuk berhenti)")
    _log_start()
    log.info("mulai di port %d", p)
    notify.start()
    threading.Thread(target=_print_mt5, daemon=True).start()   # MT5 bisa lama; jangan menahan server
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log.info("berhenti: Ctrl+C")
    except BaseException:
        log.exception("berhenti karena galat")
        raise


if __name__ == "__main__":
    main()
