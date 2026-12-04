"""Conexion IQ Option via iqoptionapi (opcional). Nunca ejecuta operaciones reales.
Si el paquete no esta instalado o no hay credenciales: desincronizado, sin fabricar datos."""
import threading
from .config import get_config, redact

_lock=threading.Lock(); _api=None; _status={"connected":False,"mode":"DEMO","balance":None,"error":"No conectado"}

def status(): return dict(_status)

def connect(email=None, password=None, mode="DEMO"):
    global _api
    cfg=get_config()["iq"]
    email=email or cfg.get("email"); password=password or cfg.get("password"); mode=(mode or "DEMO").upper()
    if not email or not password:
        _status.update(connected=False,error="Faltan credenciales IQ Option"); return status()
    try:
        from iqoptionapi.stable import IQ_Option_API
    except Exception as e:
        _status.update(connected=False,error="FALTA LA LIBRERIA iqoptionapi. Instala: pip install iqoptionapi  y reinicia el servidor (python3 -m app.server). Detalle: "+redact(e)); return status()
    with _lock:
        try:
            api=IQ_Option_API(email,password); ok,reason=api.connect(email,password)
            if not ok:
                _status.update(connected=False,error=f"Conexion rechazada: {redact(reason)}"); return status()
            if mode=="DEMO": api.set_balance_mode(api.PRACTICE) if hasattr(api,"PRACTICE") else None
            _api=api; _status.update(connected=True,mode=mode,error="",
                balance=api.get_balance() if hasattr(api,"get_balance") else None)
        except Exception as e:
            _status.update(connected=False,error=redact(e))
    return status()

def get_candles(asset, timeframe, count=200):
    if _api is None: return None, "No conectado a IQ Option"
    try:
        end=_api.get_server_timestamp()
        data=_api.get_candles(asset, timeframe, count, end)
        return data, None
    except Exception as e: return None, redact(e)

def get_server_ts():
    if _api is None: return None
    try: return int(_api.get_server_timestamp())
    except Exception: return None

def get_assets():
    if _api is None: return []
    try:
        a=_api.get_all_open_time()
        return list(a.keys()) if isinstance(a,dict) else []
    except Exception: return []

def test_connection():
    return connect()
