"""Ambil data H1 crypto dari terminal MT5 Exness (hanya membaca data, tanpa order)."""
from datetime import datetime, timezone
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data_cache" / "crypto"
COINS = ["BTCUSD", "ETHUSD", "LTCUSD", "XRPUSD", "BCHUSD", "SOLUSD", "BNBUSD", "ADAUSD", "DOTUSD",
         "LNKUSD", "LINKUSD", "DOGEUSD", "AVAXUSD", "UNIUSD", "FILUSD", "XLMUSD", "ATOMUSD", "TRXUSD"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe", timeout=60000)
    sf = OUT / "specs.pkl"
    specs = pd.read_pickle(sf) if sf.exists() else {}
    for s in COINS:
        if s in specs and (OUT / f"{s}_H1.pkl").exists():
            continue
        if not mt5.symbol_select(s, True):
            continue
        i = mt5.symbol_info(s)
        if i is None:
            continue
        r = mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_H1, 0, 99000)
        if r is None or len(r) < 2000:
            continue
        d = pd.DataFrame(r)
        d["time"] = pd.to_datetime(d.time, unit="s")
        d["spread_px"] = d.spread * i.point
        d[["time", "open", "high", "low", "close", "tick_volume", "spread_px"]].to_pickle(OUT / f"{s}_H1.pkl")
        specs[s] = dict(point=i.point, contract=i.trade_contract_size, minlot=i.volume_min, step=i.volume_step,
                        swap_long=i.swap_long, swap_short=i.swap_short, swap_mode=i.swap_mode,
                        first=str(d.time.iloc[0]), n=len(d),
                        spread_med_pct=float((d.spread_px / d.close).iloc[-2000:].median() * 100))
        print(s, specs[s], flush=True)
        pd.to_pickle(specs, sf)
    mt5.shutdown()


if __name__ == "__main__":
    main()
