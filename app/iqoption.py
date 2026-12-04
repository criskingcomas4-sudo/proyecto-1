"""Adaptador IQ Option iqoptionapi 7.1.1 via iqoptionapi.stable_api.IQ_Option (API real).
Formato velas 7.x: api.candles.candles_data = [[ts,open,close,high,low],...] tras getcandles(active_id,size,count,endtime).
Sin libreria/credenciales: desincronizado, sin fabricar datos. Nunca opera en REAL."""
import importlib, threading, time
from .config import get_config, redact
_lock=threading.Lock(); _api=None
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
        return int(v) if v else None
    except Exception: return None
def _active_id(asset):
    # get_active_id: EURUSD->? estable en iqoptionapi; fallback get_all_ACTIVES_OPCODE invertido
    try: return _api.get_active_id(asset)
    except Exception:
        try:
            ops=_api.get_all_ACTIVES_OPCODE()
            return {v:k for k,v in ops.items()}.get(asset) if isinstance(ops,dict) else None
        except Exception: return None
def get_candles(asset,timeframe,count=200,timeout=15):
    if _api is None: return None,"No conectado a IQ Option"
    end=get_server_ts()
    # Via stable_api.get_candles(asset,size,count,endtime) si existe
    if hasattr(_api,"get_candles"):
        try:
            d=_api.get_candles(asset,int(timeframe),int(count),int(end))
            if d: return _norm(d),None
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
            if data: return _norm(data),None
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
OTC_FALLBACK=["EURUSDOTC","GBPUSDOTC","EURGPBOTC","USDJPYOTC","AUDUSDOTC","USDCADOTC","AUDCADOTC","NZDUSDOTC","EURJPYOTC","GBPJPYOTC","AUDJPYOTC","CADJPYOTC","CHFJPYOTC","EURCADOTC","EURAUDOTC","GBPJPYOTC","USDCHFPOTC"]
def filter_otc(names):
    out=[]
    for n in names or []:
        s=str(n).upper().replace(" ","").replace("-","").replace("/","")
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
def get_otc_assets():
    """Todos los pares OTC disponibles segun la API; fallback a lista comun si la API no los expone."""
    if _api is None: return []
    otc=filter_otc(get_assets())
    return otc if otc else list(OTC_FALLBACK)
def test_connection(): return connect()
