"""MT5 di proses terpisah. Paket MetaTrader5 menahan seluruh proses Python selama tiap panggilan (initialize bisa
±60 detik bila MT5 tidak menjawab), jadi bila dipanggil langsung, server ikut beku. Di sini hanya proses anak yang
beku; bila terlalu lama, ia dimatikan dan dibuat lagi. Hanya fungsi BACA yang diizinkan; order tidak bisa lewat sini.
"""
import pickle
import queue
import struct
import subprocess
import sys
import threading
import types
from pathlib import Path

READ_ONLY = {"initialize", "shutdown", "last_error", "terminal_info", "account_info", "symbol_select", "symbol_info",
             "symbol_info_tick", "symbols_get", "copy_rates_from_pos", "copy_ticks_range", "positions_get",
             "history_deals_get"}
CALL_TIMEOUT, INIT_TIMEOUT = 30, 75


class Down(ConnectionError):
    """MT5 tidak menjawab / proses anak mati."""


def _write(f, obj):
    b = pickle.dumps(obj, protocol=5)
    f.write(struct.pack("<Q", len(b)) + b)
    f.flush()


def _read(f):
    h = f.read(8)
    if len(h) < 8:
        raise EOFError
    n = struct.unpack("<Q", h)[0]
    b = f.read(n)
    if len(b) < n:
        raise EOFError
    return pickle.loads(b)


class Client:
    """Pengganti modul MetaTrader5: client.symbol_info(...), client.TIMEFRAME_H1, dst."""

    def __init__(self, cmd=None):
        self._p = subprocess.Popen(cmd or [sys.executable, "-m", "terminal.mt5proc"],
                                   cwd=Path(__file__).resolve().parent.parent, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._q, self._l = queue.Queue(), threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()
        self._const = self._get(60)

    def _reader(self):
        try:
            while True:
                self._q.put(_read(self._p.stdout))
        except Exception:
            self._q.put(None)

    def _get(self, timeout):
        try:
            r = self._q.get(timeout=timeout)
        except queue.Empty:
            self.close()
            raise Down(f"MT5 tidak menjawab {timeout} detik") from None
        if r is None:
            self.close()
            raise Down("proses MT5 berhenti")
        ok, val = r
        if not ok:
            raise RuntimeError(val)
        return val

    def alive(self):
        return self._p.poll() is None

    def close(self):
        try:
            self._p.kill()
        except OSError:
            pass

    def _call(self, name, a, k):
        with self._l:
            if not self.alive():
                raise Down("proses MT5 berhenti")
            try:
                _write(self._p.stdin, (name, a, k))
            except (OSError, ValueError):
                self.close()
                raise Down("proses MT5 berhenti") from None
            return self._get(INIT_TIMEOUT if name == "initialize" else CALL_TIMEOUT)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name in READ_ONLY:
            return lambda *a, **k: self._call(name, a, k)
        try:
            return self._const[name]
        except KeyError:
            raise AttributeError(name) from None


def _plain(x):
    """Tick/SymbolInfo/... bawaan MT5 tidak bisa dikirim antarproses -> SimpleNamespace."""
    if hasattr(x, "_asdict"):
        return types.SimpleNamespace(**{k: _plain(v) for k, v in x._asdict().items()})
    if isinstance(x, tuple):
        return tuple(_plain(v) for v in x)
    return x


def worker():
    fin, fout = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    try:
        import MetaTrader5 as m
        _write(fout, (True, {k: v for k, v in vars(m).items() if k.isupper() and isinstance(v, int)}))
    except Exception as e:
        return _write(fout, (False, str(e)))
    while True:
        try:
            name, a, k = _read(fin)
        except EOFError:                 # server ditutup
            return
        try:
            if name not in READ_ONLY:
                raise PermissionError(name)
            r = (True, _plain(getattr(m, name)(*a, **k)))
        except Exception as e:
            r = (False, f"{type(e).__name__}: {e}")
        _write(fout, r)


if __name__ == "__main__":
    worker()
