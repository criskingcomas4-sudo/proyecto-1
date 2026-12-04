"""Adaptador IQ Option iqoptionapi 7.1.1 via iqoptionapi.stable_api.IQ_Option (API real).
Formato velas 7.x: api.candles.candles_data = [[ts,open,close,high,low],...] tras getcandles(active_id,size,count,endtime).
Sin libreria/credenciales: desincronizado, sin fabricar datos. Nunca opera en REAL."""
import importlib, threading, time
from .config import get_config, redact
_lock=threading.Lock(); _api=None; _candle_cache={}
_status={"connected":False,"mode":"DEMO","balance":None,"error":"No conectado","lib":None}
def status(): return dict(_status)
def _load():
    errs=[]
    for m,a in [("iqoptionapi.stable_api","IQ_Option"),("iqoptionapi.stable","IQ_Option_API"),("iqoptionapi.api","IQOptionAPI")]:
        try:
            mod=importlib.import_module(m)
            if hasattr(mod,a): _status["lib"]=f"{m}.{a}"; return getattr(mod,a),errs
            errs.append(f"{m}: sin {a}")
        except Exception as e: errs.append(f"{m}: {e}")
    return None,errs
def connect(email=None,password=None,mode="DEMO"):
    global _api
    cfg=get_config()["iq"]; email=(email or cfg.get("email") or "").strip(); password=password or cfg.get("password") or ""; mode=(mode or "DEMO").upper()
    if not email or not password: _status.update(connected=False,error="Faltan credenciales IQ Option"); return status()
    cls,errs=_load()
    if cls is None: _status.update(connected=False,error="iqoptionapi no cargable. Instala 7.1.1: pip install -U git+https://github.com/iqoptionapi/iqoptionapi.git@7.1.1 y reinicia el servidor. Detalle: "+" | ".join(errs)); return status()
    with _lock:
        try:
            api=cls(email,password)
            # stable_api.IQ_Option: connect() sin args devuelve (ok,reason); __init__ no conecta
            try: r=api.connect()
            except TypeError: r=api.connect(email,password)
            if isinstance(r,tuple): ok,reason=bool(r[0]),str(r[1] if len(r)>1 else "")
            elif isinstance(r,bool): ok,reason=r,""
            else: ok,reason=True,""
            if not ok: _status.update(connected=False,error=f"Conexion rechazada: {redact(reason)}"); return status()
            if mode=="DEMO":
                try: api.change_balance("PRACTICE")
                except Exception:
                    try: api.changebalance.change_balance(0)
                    except Exception: pass
            _api=api; bal=None
            try: bal=api.get_balance()
            except Exception: pass
            _status.update(connected=True,mode=mode,error="",balance=bal)
        except Exception as e: _status.update(connected=False,error=redact(e))
    return status()
def get_server_ts():
    if _api is None: return None
    try:
        v=_api.get_server_timestamp()
        v=int(v) if v else None
        return v//1000 if v and v>10**12 else v
    except Exception: return None
def _active_id(asset):
    """ID numerico del activo: 1) constants.ACTIVES ('EURUSD-OTC'), 2) get_active_id, 3) opcode invertido."""
    a=_norm_name(asset)
    try:
        from iqoptionapi.constants import ACTIVES
        for k,v in ACTIVES.items():
            if _norm_name(k)==a: return int(v)
        # buscar variante con guion (EURUSD-OTC)
        for k,v in ACTIVES.items():
            if "-OTC" in str(k).upper() and _norm_name(k)==a: return int(v)
    except Exception: pass
    try: return _api.get_active_id(asset)
    except Exception:
        try:
            ops=_api.get_all_ACTIVES_OPCODE()
            if isinstance(ops,dict): return {v:k for k,v in ops.items()}.get(asset)
        except Exception: pass
    return None
def _api_name(asset):
    a=str(asset).upper()
    return a[:-3]+"-OTC" if a.endswith("OTC") and "-OTC" not in a else a
def get_candles(asset,timeframe,count=200,timeout=15):
    asset=_api_name(asset); key=(asset,int(timeframe))
    with _lock:
        c=_candle_cache.get(key)
    if c and (time.time()-c[0])<10: return [dict(x) for x in c[1]],None
    if _api is None: return None,"No conectado a IQ Option"
    end=get_server_ts()
    # Via stable_api.get_candles(asset,size,count,endtime) si existe
    if hasattr(_api,"get_candles"):
        try:
            d=_api.get_candles(asset,int(timeframe),int(count),int(end))
            if d:
                n=_norm(d)
                with _lock: _candle_cache[key]=(time.time(),n)
                return n,None
        except Exception as e: last=e
    else: last=None
    # Via baja: getcandles(active_id,size,count,end) + espera candles_data (asincrono ws)
    aid=_active_id(asset)
    if aid is None: return None,redact(f"Activo no reconocido: {asset} (get_active_id fallo). Error previo: {last}")
    try:
        try: _api.api.candles.candles_data=None
        except Exception: pass
        _api.api.getcandles(int(aid),int(timeframe),int(count),int(end))
        t0=time.time()
        while time.time()-t0<timeout:
            try: data=_api.api.candles.candles_data
            except Exception: data=None
            if data:
                n=_norm(data)
                with _lock: _candle_cache[key]=(time.time(),n)
                return n,None
            time.sleep(0.2)
        return None,f"Timeout {timeout}s esperando velas {asset} por websocket (active_id={aid})"
    except Exception as e: return None,redact(e)
def _norm(raw):
    out=[]
    for r in raw or []:
        if isinstance(r,dict):
            ts=r.get("from") or r.get("ts") or r.get("time"); 
            if ts is None or "close" not in r: continue
            out.append({"from":int(ts),"open":float(r.get("open",r["close"])),"high":float(r.get("high",r["close"])),"low":float(r.get("low",r["close"])),"close":float(r["close"]),"volume":float(r.get("volume",0) or 0)})
        elif isinstance(r,(list,tuple)) and len(r)>=5:  # 7.x: [ts,open,close,high,low]
            out.append({"from":int(r[0]),"open":float(r[1]),"close":float(r[2]),"high":float(r[3]),"low":float(r[4]),"volume":0.0})
    return out
OTC_FALLBACK=["EURUSDOTC","GBPUSDOTC","EURGPBOTC","USDJPYOTC","AUDUSDOTC","USDCADOTC","AUDCADOTC","NZDUSDOTC","EURJPYOTC","GBPJPYOTC","AUDJPYOTC","CADJPYOTC","CHFJPYOTC","EURCADOTC","EURAUDOTC","USDCHFPOTC","USDZAROTC"]
def _norm_name(n):
    return str(n).upper().replace(" ","").replace("-","").replace("/","")
def filter_otc(names):
    out=[]
    for n in names or []:
        s=_norm_name(n)
        if "OTC" in s and s not in out: out.append(s)
    return sorted(out)
def get_assets():
    if _api is None: return []
    for c in [lambda:_api.get_all_open_time(),lambda:_api.get_all_ACTIVES_OPCODE()]:
        try:
            a=c()
            if isinstance(a,dict): return list(a.keys()) if a and isinstance(next(iter(a.values())),bool) else list(a.values())
            if isinstance(a,list): return [str(x) for x in a]
        except Exception: pass
    return []
FOREX=["EURUSD","GBPUSD","USDJPY","EURGBP","EURJPY","GBPJPY","AUDUSD","USDCAD","AUDCAD","NZDUSD","USDCHF","EURCAD","EURAUD","AUDJPY","CADJPY","CHFJPY"]
def get_forex():
    try:
        from iqoptionapi.constants import ACTIVES
        fx=[_norm_name(k) for k in ACTIVES.keys() if "OTC" not in str(k).upper() and _norm_name(k) in FOREX]
        return sorted(set(fx)) or list(FOREX)
    except Exception: return list(FOREX)
def _otc_from_constants():
    """iqoptionapi 7.1.1: iqoptionapi.constants.ACTIVES = {nombre: id} con 'EURUSD-OTC' etc."""
    try:
        from iqoptionapi.constants import ACTIVES
        return filter_otc(list(ACTIVES.keys()))
    except Exception: return []
def get_otc_assets():
    """Todos los pares OTC: 1) constants.ACTIVES de la libreria, 2) API en vivo, 3) fallback."""
    if _api is None: return []
    otc=_otc_from_constants() or filter_otc(get_assets())
    return otc if otc else list(OTC_FALLBACK)
def test_connection(): return connect()
