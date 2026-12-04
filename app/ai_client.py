"""Cliente IA GLM via Deploy (formato compatible OpenAI Chat Completions).
La URL/modelo/clave los introduce el usuario en el panel. Nunca se loguea la clave."""
import json, time, urllib.request
from .config import get_config, redact

def _call(url, key, model, payload, timeout=30):
    req=urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json","Authorization":f"Bearer {key}"}, method="POST")
    t0=time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode()), round((time.time()-t0)*1000)

def ask(prompt):
    cfg=get_config()["ai"]
    if not cfg.get("enabled") or not cfg.get("api_url") or not cfg.get("api_key") or not cfg.get("model"):
        return {"decision":"ESPERAR","reason":"IA no configurada/habilitada","latency_ms":None,"ok":False}
    payload={"model":cfg["model"],"temperature":cfg.get("temperature",0.2),
             "response_format":{"type":"json_object"},
             "messages":[{"role":"system","content":"Responde SOLO JSON {\"decision\":\"CALL|PUT|ESPERAR\",\"reason\":\"...\",\"quality\":0-100}. No inventes datos."},
                         {"role":"user","content":prompt}]}
    try:
        data, ms=_call(cfg["api_url"], cfg["api_key"], cfg["model"], payload)
        text=data["choices"][0]["message"]["content"]
        parsed=json.loads(text)
        dec=str(parsed.get("decision","ESPERAR")).upper()
        if dec not in ("CALL","PUT","ESPERAR"): dec="ESPERAR"
        return {"decision":dec,"reason":str(parsed.get("reason",""))[:300],"quality":parsed.get("quality"),"latency_ms":ms,"ok":True}
    except Exception as e:
        return {"decision":"ESPERAR","reason":redact(e)[:300],"latency_ms":None,"ok":False}

def test_connection():
    cfg=get_config()["ai"]
    if not cfg.get("api_url"): return {"ok":False,"error":"API URL vacia","latency_ms":None}
    # Prueba minima con el formato configurado; si el proveedor usa otro formato, el error se muestra tal cual.
    try:
        # GET a la URL sin clave en logs; muchos endpoints responden 404/405 = alcanzables
        t0=time.time()
        req=urllib.request.Request(cfg["api_url"], headers={"Authorization":f"Bearer {cfg.get('api_key','')}"})
        urllib.request.urlopen(req, timeout=15)
        return {"ok":True,"latency_ms":round((time.time()-t0)*1000),"error":""}
    except urllib.error.HTTPError as e:
        # 4xx del proveedor = servidor alcanzable; revisar URL/modelo en el panel
        return {"ok":e.code<500,"latency_ms":None,"error":f"HTTP {e.code} - verifica URL/modelo del servicio Deploy"}
    except Exception as e:
        return {"ok":False,"latency_ms":None,"error":redact(e)[:300]}
