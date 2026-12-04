"""Motor tecnico independiente: indicadores, Fibonacci, estructura, liquidez, rechazos.
Sin IA. Todo se calcula desde velas reales cerradas."""
import math
from .models import Candle

def ema(values, period):
    if len(values) < period: return None
    k = 2/(period+1); e = sum(values[:period])/period
    for v in values[period:]: e = v*k + e*(1-k)
    return e

def rsi(closes, period=14):
    if len(closes) <= period: return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i]-closes[i-1]; gains.append(max(d,0)); losses.append(max(-d,0))
    ag = sum(gains[-period:])/period; al = sum(losses[-period:])/period
    if al == 0: return 100.0 if ag else 50.0
    return 100 - 100/(1+ag/al)

def atr(candles, period=14):
    if len(candles) <= period: return None
    trs=[]
    for i in range(1,len(candles)):
        c=candles[i]; p=candles[i-1].close
        trs.append(max(c.high-c.low, abs(c.high-p), abs(c.low-p)))
    return sum(trs[-period:])/period

def swings(candles, n=5):
    highs=[]; lows=[]
    for i in range(n, len(candles)-n):
        w=candles[i-n:i+n+1]
        if candles[i].high == max(x.high for x in w): highs.append((candles[i].ts, candles[i].high))
        if candles[i].low == min(x.low for x in w): lows.append((candles[i].ts, candles[i].low))
    return highs, lows

def structure(candles):
    """BOS/CHoCH simplificado: ultimo swing roto en direccion contraria/favorable."""
    highs, lows = swings(candles, 3)
    trend="LATERAL"; bos=None; choch=None
    if len(highs)>=2 and len(lows)>=2:
        hh = highs[-1][1] > highs[-2][1]; hl = lows[-1][1] > lows[-2][1]
        lh = highs[-1][1] < highs[-2][1]; ll = lows[-1][1] < lows[-2][1]
        if hh and hl: trend="ALCISTA"
        elif lh and ll: trend="BAJISTA"
    last=candles[-1]
    if highs and last.close > highs[-1][1]: bos="BOS_ALCISTA"
    if lows and last.close < lows[-1][1]: bos="BOS_BAJISTA"
    # CHoCH: ruptura del ultimo swing opuesto tras tendencia previa
    if trend=="ALCISTA" and lows and last.close < lows[-1][1]: choch="CHOCH_BAJISTA"
    if trend=="BAJISTA" and highs and last.close > highs[-1][1]: choch="CHOCH_ALCISTA"
    return {"trend":trend,"bos":bos,"choch":choch,"swing_highs":highs[-3:],"swing_lows":lows[-3:]}

def fibonacci(candles, lookback=50):
    w=candles[-lookback:]
    hi=max(c.high for c in w); lo=min(c.low for c in w)
    if hi==lo: return {"levels":{},"zone":None,"price":candles[-1].close}
    rng=hi-lo; price=candles[-1].close
    levels={r: hi-r*rng for r in (0.382,0.5,0.618)}  # retroceso desde el maximo
    zone=None
    for r,lvl in levels.items():
        if abs(price-lvl) <= rng*0.02: zone=r
    return {"high":hi,"low":lo,"levels":{str(k):v for k,v in levels.items()},"zone":zone,"price":price}

def wick_analysis(candles):
    c=candles[-1]; rng=c.range or 1e-12
    up, lo, body = c.upper_wick/rng, c.lower_wick/rng, c.body/rng
    pin_bull = lo>=0.6 and body<=0.35
    pin_bear = up>=0.6 and body<=0.35
    # micro-rechazos consecutivos (ultimas 3 velas)
    consec_low=sum(1 for x in candles[-3:] if x.lower_wick/(x.range or 1e-12)>=0.5)
    consec_up=sum(1 for x in candles[-3:] if x.upper_wick/(x.range or 1e-12)>=0.5)
    return {"upper_ratio":round(up,3),"lower_ratio":round(lo,3),"body_ratio":round(body,3),
            "pin_bull":pin_bull,"pin_bear":pin_bear,"micro_reject_low":consec_low,"micro_reject_up":consec_up}

def liquidity(candles):
    highs,lows=swings(candles,3); c=candles[-1]; prev=candles[-2]
    sweep_bull=False; sweep_bear=False
    if lows:
        prev_low=lows[-1][1]
        # barrido: mecha bajo el minimo previo y cierre de vuelta por encima
        if c.low < prev_low and c.close > prev_low: sweep_bull=True
    if highs:
        prev_high=highs[-1][1]
        if c.high > prev_high and c.close < prev_high: sweep_bear=True
    return {"sweep_bullish":sweep_bull,"sweep_bearish":sweep_bear,
            "prior_high":highs[-1][1] if highs else None,"prior_low":lows[-1][1] if lows else None}

def analyze(candles):
    closes=[c.close for c in candles]
    e9=ema(closes,9); e21=ema(closes,21); a=atr(candles); r=rsi(closes)
    st=structure(candles); fib=fibonacci(candles); wk=wick_analysis(candles); liq=liquidity(candles)
    direction="ESPERAR"
    if e9 and e21: direction="CALL" if e9>e21 else ("PUT" if e9<e21 else "ESPERAR")
    trend_strength=0.0
    if e9 and e21 and abs(e9-e21)>0: trend_strength=min(100.0, abs(e9-e21)/(a or 1e-12)*50)
    return {"ema9":e9,"ema21":e21,"rsi":r,"atr":a,"direction":direction,
            "trend_strength":round(trend_strength,1),"structure":st,"fibonacci":fib,
            "wicks":wk,"liquidity":liq,"last_close":candles[-1].close,"last_ts":candles[-1].ts}
