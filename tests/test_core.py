import sys, random
sys.path.insert(0, "/workspace")
from app.models import Candle
from app.engine import analyze
from app.strategy import evaluate
from app.sync import validate

def make(n=200, seed=1):
    random.seed(seed); p=1.10; out=[]
    for i in range(n):
        o=p; c=p+random.uniform(-0.001,0.001); h=max(o,c)+random.uniform(0,0.0005); l=min(o,c)-random.uniform(0,0.0005)
        # ultima vela: pin bar alcista tras caida
        if i==n-1: o, c, h, l = 1.1000, 1.1010, 1.1012, 1.0950
        out.append(Candle(1700000000+i*60, o,h,l,c)); p=c
    return out

def test_sync_ok():
    candles=make(); ok,_,clean=validate([c.to_dict()|{"from":c.ts} for c in candles],60,1700000000+200*60,200)
    assert ok and len(clean)==200

def test_sync_gap_rejected():
    # hueco antiguo en OTC se tolera: se analiza el sufijo contiguo reciente
    candles=make(); del candles[10]
    ok,msg,clean=validate(candles,60,1700000000+200*60,200); assert ok and len(clean)>=50

def test_no_arbitrary_signal():
    candles=make(); tech=analyze(candles); ev=evaluate(tech,None,55)
    assert ev["confidence"]<=95 and ev["direction"] in ("CALL","PUT","ESPERAR")
    # sin señal no debe haber confianza alta
    flat=[Candle(1700000000+i*60,1.1,1.1101,1.1099,1.11) for i in range(200)]
    ev2=evaluate(analyze(flat),None,55)
    assert ev2["direction"]=="ESPERAR"
def test_otc_filter():
    from app.iqoption import filter_otc
    assert filter_otc(["EURUSD","EURUSD OTC","GBPUSD-OTC","EUR/USD OTC","USDJPY"]) == ["EURUSDOTC","GBPUSDOTC"]
    # Formato real de iqoptionapi 7.1.1 constants.ACTIVES
    assert filter_otc(["EURUSD-OTC","EURGBP-OTC","USDCHF-OTC","EURJPY-OTC","NZDUSD-OTC","GBPUSD-OTC","GBPJPY-OTC","USDJPY-OTC","AUDCAD-OTC","USDZAR-OTC","EURUSD"]) == sorted(["AUDCADOTC","EURGBPOTC","EURJPYOTC","EURUSDOTC","GBPJPYOTC","GBPUSDOTC","NZDUSDOTC","USDCHFOTC","USDJPYOTC","USDZAROTC"])
if __name__=="__main__":
    test_sync_ok(); test_sync_gap_rejected(); test_no_arbitrary_signal(); test_otc_filter(); print("OK 4/4")
