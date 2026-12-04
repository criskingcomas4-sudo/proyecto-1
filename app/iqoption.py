"""Adaptador IQ Option: iqoptionapi 1.x (.stable.IQ_Option_API) y 7.x (.api.IQOptionAPI).
Sin libreria/credenciales: desincronizado, sin fabricar datos. Nunca opera en REAL."""
import importlib, threading
from .config import get_config, redact
_lock=threading.Lock(); _api=None; _cls=None
_status={"connected":False,"mode":"DEMO","balance":None,"error":"No conectado","lib":None}
def status(): return dict(_status)
def _load():
    global _cls
    if _cls: return _cls,[]
    errs=[]
    for m,attrs in [("iqoptionapi.stable",("IQ_Option_API","IQOptionAPI")),("iqoptionapi.api",("IQOptionAPI","IQ_Option_API")),("iqoptionapi.stable_api",("IQ_Option_API","IQOptionAPI")),("iqoptionapi",("IQ_Option_API","IQOptionAPI")),("iqoptionapi.iqoptionapi",("IQ_Option_API","IQOptionAPI"))]:
        try:
            mod=importlib.import_module(m)
            for a in attrs:
                if hasattr(mod,a): _cls=getattr(mod,a); _status["lib"]=f"{m}.{a}"; return _cls,errs
            errs.append(f"{m}: sin clase {[x for x in dir(mod) if not x.startswith('_')][:6]}")
        except Exception as e: errs.append(f"{m}: {e}")
    return None,errs
def _make(cls,e,p):
    for args in [(e,p),("iqoption.com",e,p),("iqoption.com",e,p,None),()]:
        try: return cls(*args)
        except TypeError: continue
    return cls("iqoption.com",e,p)
def _conn(api,e,p):
    for args in [(e,p),()]:
        try: r=api.connect(*args)
        except TypeError: continue
        except Exception as ex: return False,str(ex)
        if isinstance(r,tuple): return bool(r[0]),str(r[1] if len(r)>1 else "")
        if isinstance(r,bool): return r,""
        return True,""
    return False,"connect() sin firma compatible"
def _demo(api):
    for fn,args in [("set_balance_mode",("PRACTICE",)),("set_balance_mode",(0,)),("change_balance",(0,))]:
        try:
            if hasattr(api,fn): getattr(api,fn)(*args); return
        except Exception: pass
    try:
        if hasattr(api,"changebalance"): api.changebalance.change_balance(0)
    except Exception: pass
def connect(email=None,password=None,mode="DEMO"):
    global _api
    cfg=get_config()["iq"]; email=(email or cfg.get("email") or "").strip(); password=password or cfg.get("password") or ""; mode=(mode or "DEMO").upper()
    if not email or not password: _status.update(connected=False,error="Faltan credenciales IQ Option"); return status()
    cls,errs=_load()
    if cls is None: _status.update(connected=False,error="iqoptionapi no cargable. Instala 7.1.1: pip install -U git+https://github.com/iqoptionapi/iqoptionapi.git@7.1.1 y reinicia el servidor. Detalle: "+" | ".join(errs)); return status()
    with _lock:
        try:
            api=_make(cls,email,password); ok,reason=_conn(api,email,password)
            if not ok: _status.update(connected=False,error=f"Conexion rechazada: {redact(reason)}"); return status()
            if mode=="DEMO": _demo(api)
            _api=api; bal=None
            try: bal=api.get_balance() if hasattr(api,"get_balance") else None
            except Exception: pass
            if bal is None:
                try: bal=api.getprofile.get_profile().get("balance")
                except Exception: pass
            _status.update(connected=True,mode=mode,error="",balance=bal)
        except Exception as e: _status.update(connected=False,error=redact(e))
    return status()
def get_server_ts():
    if _api is None: return None
    for c in [lambda:_api.get_server_timestamp(),lambda:_api.timesync.server_timestamp(),lambda:_api.timesync.server_time(),lambda:_api.get_server_time()]:
        try:
            v=c()
            if v: return int(v)
        except Exception: pass
    return None
def _norm(raw):
    out=[]
    for r in raw or []:
        if not isinstance(r,dict): continue
        ts=r.get("from") or r.get("ts") or r.get("time") or r.get("epoch") or r.get("timestamp")
        if ts is None or "close" not in r: continue
        out.append({"from":int(ts),"open":float(r.get("open",r["close"])),"high":float(r.get("high",r["close"])),"low":float(r.get("low",r["close"])),"close":float(r["close"]),"volume":float(r.get("volume",r.get("tick_volume",0)) or 0)})
    return out
def get_candles(asset,timeframe,count=200):
    if _api is None: return None,"No conectado a IQ Option"
    end=get_server_ts(); cands=[lambda:_api.get_candles(asset,timeframe,count,end)]
    for obj in (getattr(_api,"getcandles",None),getattr(_api,"candles",None)):
        if obj is not None:
            for n in ("get_candles","get_candles_payout","get"):
                if hasattr(obj,n):
                    f=getattr(obj,n); cands += [lambda f=f:f(asset,timeframe,count,end), lambda f=f:f(asset,timeframe,count)]
    last=None
    for c in cands:
        try:
            d=_norm(c())
            if d: return d,None
        except Exception as e: last=e
    return None,redact(f"No se pudieron obtener velas {asset}: {last}")
def get_assets():
    if _api is None: return []
    for c in [lambda:_api.get_all_open_time(),lambda:_api.get_open_assets()]:
        try:
            a=c()
            if isinstance(a,dict): return list(a.keys())
            if isinstance(a,list): return [str(x) for x in a]
        except Exception: pass
    return []
def test_connection(): return connect()
