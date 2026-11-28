"""Berapa kali gagal beruntun yang terbaik per pair? Grid fails 0..4, dengan/tanpa 'jangan kejar'.
Sharpe (t) & Sharpe paruh 1/2. Mesin Quant Lab (spread + swap Exness)."""
import sys, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade\scalp")
from terminal import quant
from clean_start import clean_start
SYMS = ["XAUUSD","BTCUSD","ETHUSD","XAGUSD","UK100","JP225","US500","USTEC","US30"]
for tf in ["H1","H4"]:
  for kejar in [1.0, 99]:
    print(f"\n### {tf} | {'jangan kejar <1 ATR' if kejar<50 else 'tanpa jangan kejar'}  (Sharpe t [paruh1/paruh2] trade)")
    for s in SYMS:
        cells=[]
        for fl in range(5):
            r=quant.backtest(s,tf,"ema_smart",{"fails":fl,"max_atr":kejar},bars=60000, start=clean_start(s, tf))
            a,h1,h2=r["all"],r["first_half"],r["second_half"]
            g=lambda x,k:(x.get(k) or 0)
            mark="*" if g(h1,'sharpe')>0 and g(h2,'sharpe')>0 and g(a,'t')>=2 else ("+" if g(h1,'sharpe')>0 and g(h2,'sharpe')>0 else " ")
            cells.append(f"{fl}x:{g(a,'sharpe'):5.2f}({g(a,'t'):5.2f})[{g(h1,'sharpe'):5.2f}/{g(h2,'sharpe'):5.2f}]{a.get('trades',0):4d}{mark}")
        print(f"{s:7s} "+" | ".join(cells))
