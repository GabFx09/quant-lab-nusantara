import sys, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade\scalp")
from terminal import quant
from clean_start import clean_start
for tf in ["H1","H4"]:
  for s in ["XAUUSD","BTCUSD","ETHUSD","XAGUSD","UK100","JP225","US500","USTEC","US30"]:
    out=[]
    for k,p in [("ema_cross",{"long_only":True}),("ema_smart",{"fails":2,"long_only":True}),("sma_trend",{})]:
        try: a=quant.backtest(s,tf,k,p,bars=60000, start=clean_start(s, tf))["all"]
        except Exception as e: out.append(f"ERR {e}"); continue
        out.append(f"PF {a.get('pf') or 0:4.2f} Sh {a.get('sharpe') or 0:5.2f} t {a.get('t') or 0:5.2f} DD {100*(a.get('maxdd') or 0):6.1f}")
    print(f"{tf} {s:7s} | cross long: {out[0]} | smart long: {out[1]} | SMA200 long: {out[2]}")
