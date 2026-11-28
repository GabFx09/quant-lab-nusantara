import sys, time, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade")
sys.path.insert(0, r"C:\users\gabri\file-quantitative-trade\scalp")
from terminal import quant
from clean_start import clean_start
SYMS = ["XAUUSD","BTCUSD","ETHUSD","XAGUSD","UK100","JP225","US500","USTEC","US30"]
VARS = [("ema_cross", {}, "EMA 9/21+200"),
        ("ema_smart", {"fails":0}, "+jangan kejar"),
        ("ema_smart", {"fails":1}, "+kejar+1 gagal"),
        ("ema_smart", {"fails":2}, "+kejar+2 gagal")]
t0=time.time()
for tf in ["H1","H4"]:
    print(f"\n######## {tf}")
    print(f"{'simbol':7s} {'varian':16s} {'trade':>5s} {'win%':>5s} {'PF':>5s} {'CAGR%':>6s} {'Sharpe':>6s} {'t':>5s} {'DD%':>6s} {'Sh1':>5s} {'Sh2':>5s}  periode")
    for s in SYMS:
        for k,p,lab in VARS:
            try:
                r = quant.backtest(s, tf, k, p, bars=60000, start=clean_start(s, tf))
            except Exception as e:
                print(f"{s:7s} {lab:16s} ERR {e}"); break
            a,h1,h2 = r["all"], r["first_half"], r["second_half"]
            g=lambda x,key,m=1: (x.get(key) or 0)*m
            print(f"{s:7s} {lab:16s} {a.get('trades',0):5d} {g(a,'winrate',100):5.1f} {g(a,'pf'):5.2f} {g(a,'cagr',100):6.1f} {g(a,'sharpe'):6.2f} {g(a,'t'):5.2f} {g(a,'maxdd',100):6.1f} {g(h1,'sharpe'):5.2f} {g(h2,'sharpe'):5.2f}  {r['from'][:10]}..{r['to'][:10]}")
        print()
print("detik", round(time.time()-t0,1))
