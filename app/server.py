"""Servidor stdlib + loop scanner en tiempo real. Ejecutar: python3 -m app.server"""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import iqoption, ai_client, history
from .config import get_config, save_config, public_config, redact
from .engine import analyze
from .strategy import evaluate
from .sync import validate
from .models import Signal

STATIC = Path(__file__).parent / "static"
_state = {"status": "SIN SEÑAL - MERCADO DESINCRONIZADO", "message": "Esperando conexión IQ Option",
          "candles": 0, "tech": None, "signal": None, "diagnostics": [], "server_ts": None, "last_analysis": None}
_lock = threading.Lock()
def _msg(m):
    with _lock:
        _state["message"] = m
        _state["diagnostics"] = (_state["diagnostics"] + [m])[-30:]

def scan_once():
    cfg = get_config()
    iq, sc = cfg["iq"], cfg["scanner"]
    asset, tf = iq.get("asset", "EURUSD"), (iq.get("timeframes") or [60, 300])[0]
    _msg("Analizando estructura del mercado")
    raw, err = iqoption.get_candles(asset, tf, sc.get("candles_needed", 200))
    if err or not raw:
        with _lock: _state.update(status="SIN SEÑAL - MERCADO DESINCRONIZADO", message=err or "Sin datos")
        _msg("Sin oportunidad válida"); return
    server_ts = iqoption.get_server_ts()
    ok, motivo, candles = validate(raw, tf, server_ts, sc.get("candles_needed", 200))
    with _lock: _state["candles"] = len(candles); _state["server_ts"] = server_ts
    if not ok:
        with _lock: _state.update(status=motivo, signal=None)
        _msg(motivo); return
    _msg("Detectando micro-rechazos"); _msg("Evaluando niveles de retroceso")
    tech = analyze(candles)
    _msg("Buscando barridos de liquidez"); _msg("Calculando fuerza de tendencia")
    ai = None
    if cfg["ai"].get("enabled"):
        _msg("Consultando inteligencia artificial")
        prompt = json.dumps({"asset": asset, "timeframe": tf, "tech": {k: v for k, v in tech.items() if k != "structure"},
                             "recent_candles": [c.to_dict() for c in candles[-20:]]})
        ai = ai_client.ask(prompt)
    _msg("Confirmando oportunidad")
    ev = evaluate(tech, ai, sc.get("min_score", 55))
    sig = None
    if ev["direction"] != "ESPERAR" and ev["confidence"] >= sc.get("min_confidence", 50):
        last = candles[-1]
        sig = Signal(ts=last.ts, asset=asset, timeframe=tf, direction=ev["direction"],
                     confidence=ev["confidence"], entry_price=last.close, expiry_ts=last.ts + tf,
                     reasons=ev["reasons"], contradictions=ev["contradictions"],
                     ai_decision=(ai or {}).get("decision", "ESPERAR"), ai_reason=(ai or {}).get("reason", ""), score=ev["score"])
        history.add(sig)
        _msg(f"Señal {sig.direction} generada")
    else:
        _msg("Sin oportunidad válida")
    history.resolve_pending(asset, tf, candles[-1].close, server_ts or 0)
    with _lock: _state.update(status="SINCRONIZADO" if sig is None else f"SEÑAL {sig.direction}",
                               tech={k: (v if not isinstance(v, dict) else v) for k, v in tech.items()},
                               signal=sig.to_dict() if sig else None, last_analysis=time.time())

def loop():
    while True:
        try: scan_once()
        except Exception as e: _msg(redact(e))
        time.sleep(get_config()["scanner"].get("poll_seconds", 1))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _body(self):
        try: return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception: return {}
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            f = STATIC / "index.html"; b = f.read_bytes(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if self.path == "/api/state":
            with _lock: out = dict(_state)
            out["iq"] = iqoption.status(); out["config"] = public_config(); out["stats"] = history.stats()
            out["history"] = history.list_signals(50); return self._json(out)
        if self.path == "/api/iq/assets": return self._json({"assets": iqoption.get_assets()})
        return self._json({"error": "not found"}, 404)
    def do_POST(self):
        p, body = self.path, self._body()
        if p == "/api/config": save_config(body); return self._json(public_config())
        if p == "/api/iq/connect":
            # Guardar credenciales (0600, nunca en logs) para no reescribirlas
            if body.get("email") or body.get("password"):
                save_config({"iq": {"email": (body.get("email") or "").strip(), "password": body.get("password") or "", "mode": body.get("mode", "DEMO")}})
            return self._json(iqoption.connect(body.get("email"), body.get("password"), body.get("mode", "DEMO")))
        if p == "/api/iq/test": return self._json(iqoption.test_connection())
        if p == "/api/ai/test": return self._json(ai_client.test_connection())
        if p == "/api/ai/ask": return self._json(ai_client.ask(str(body.get("prompt", ""))))
        if p == "/api/scan": scan_once(); return self._json({"ok": True})
        return self._json({"error": "not found"}, 404)

if __name__ == "__main__":
    history.init()
    threading.Thread(target=loop, daemon=True).start()
    print("Scanner Neural IA en http://127.0.0.1:8000  (modo DEMO obligatorio)")
    ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
