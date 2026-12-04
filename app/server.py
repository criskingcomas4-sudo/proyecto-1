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
          "candles": 0, "total_candles": 0, "scanned": 0, "tech": None, "signal": None, "signals": [],
          "assets_state": {}, "otc_assets": [], "diagnostics": [], "server_ts": None, "last_analysis": None}
_lock = threading.Lock()
def _msg(m):
    with _lock:
        _state["message"] = m
        _state["diagnostics"] = (_state["diagnostics"] + [m])[-30:]

def _set_asset(asset, tf, state, direction, confidence, candles, msg):
    with _lock:
        _state["assets_state"][f"{asset}|{tf}"] = {"asset": asset, "tf": tf, "state": state,
            "direction": direction, "confidence": confidence, "candles": candles, "msg": msg, "ts": time.time()}

def scan_asset(asset, cfg):
    """Escanea un par OTC en M1 y M5; devuelve lista de señales generadas."""
    iq, sc = cfg["iq"], cfg["scanner"]
    sigs = []
    tfs = iq.get("timeframes") or [60, 300]
    for tf in tfs:
        _msg(f"Escaneando {asset} M{tf//60}")
        raw, err = iqoption.get_candles(asset, tf, sc.get("candles_needed", 200), timeout=sc.get("candle_timeout", 4))
        if err or not raw:
            _set_asset(asset, tf, "ERROR", None, None, 0, str(err or "Sin datos")[:120]); continue
        server_ts = iqoption.get_server_ts()
        ok, motivo, candles = validate(raw, tf, server_ts, sc.get("candles_needed", 200))
        if not ok:
            _set_asset(asset, tf, "DESINCRONIZADO", None, None, len(candles), motivo); continue
        tech = analyze(candles)
        ai = None
        if cfg["ai"].get("enabled"):
            prompt = json.dumps({"asset": asset, "timeframe": tf, "tech": {k: v for k, v in tech.items() if k != "structure"},
                                 "recent_candles": [c.to_dict() for c in candles[-20:]]})
            ai = ai_client.ask(prompt)
        ev = evaluate(tech, ai, sc.get("min_score", 55))
        history.resolve_pending(asset, tf, candles[-1].close, server_ts or 0)
        if ev["direction"] != "ESPERAR" and ev["confidence"] >= sc.get("min_confidence", 50):
            last = candles[-1]
            sig = Signal(ts=last.ts, asset=asset, timeframe=tf, direction=ev["direction"],
                         confidence=ev["confidence"], entry_price=last.close, expiry_ts=last.ts + tf,
                         reasons=ev["reasons"], contradictions=ev["contradictions"],
                         ai_decision=(ai or {}).get("decision", "ESPERAR"), ai_reason=(ai or {}).get("reason", ""), score=ev["score"])
            history.add(sig); sigs.append(sig)
            _set_asset(asset, tf, "SEÑAL", sig.direction, sig.confidence, len(candles), " · ".join(sig.reasons)[:120])
            _msg(f"Señal {sig.direction} en {asset} M{tf//60}")
        else:
            _set_asset(asset, tf, "SIN SEÑAL", "ESPERAR", ev["confidence"], len(candles), f"Score {ev['score']}/100")
    return sigs

def scan_once():
    """Recorre todos los pares OTC por lotes."""
    cfg = get_config(); sc = cfg["scanner"]
    assets = sc.get("assets") or []
    if not assets:
        try:
            assets = iqoption.get_otc_assets()
            if sc.get("include_forex", True): assets = assets + iqoption.get_forex()
        except Exception: assets = []
    if not assets:
        with _lock: _state.update(status="SIN SEÑAL - MERCADO DESINCRONIZADO", message="Sin conexión o sin pares OTC")
        return
    with _lock: _state["otc_assets"] = assets
    if not iqoption.status().get("connected"):
        with _lock: _state.update(status="SIN SEÑAL - MERCADO DESINCRONIZADO", message="Conecta IQ Option (DEMO) para escanear pares OTC")
        return
    all_sigs = []
    for asset in assets:
        all_sigs += scan_asset(asset, cfg)
        with _lock:
            _state["scanned"] = _state.get("scanned", 0) + 1
            _state["signal"] = all_sigs[-1].to_dict() if all_sigs else None
            _state["signals"] = [s.to_dict() for s in all_sigs[-20:]]
            _state["server_ts"] = iqoption.get_server_ts()
            _state["status"] = (f"{len(all_sigs)} SEÑAL(ES) OTC" if all_sigs else "SIN SEÑAL - ESCANEANDO OTC")
            _state["last_analysis"] = time.time()

def loop():
    while True:
        try:
            with _lock: _state["scanned"] = 0; _state["signals"] = []
            scan_once()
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
        if self.path.startswith("/api/candles"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            asset = (q.get("asset") or ["EURUSDOTC"])[0].upper()
            tf = int((q.get("tf") or ["60"])[0])
            raw, err = iqoption.get_candles(asset, tf, 120, timeout=get_config()["scanner"].get("candle_timeout", 4))
            if err or not raw: return self._json({"asset": asset, "tf": tf, "candles": [], "error": err or "Sin datos"})
            st = iqoption.get_server_ts()
            ok, motivo, candles = validate(raw, tf, st, 200)
            return self._json({"asset": asset, "tf": tf, "server_ts": st, "ok": ok, "motivo": motivo,
                               "candles": [c.to_dict() for c in candles]})
        if self.path == "/api/iq/assets": return self._json({"assets": iqoption.get_otc_assets()})
        if self.path == "/api/iq/otc": 
            try: return self._json({"otc": iqoption.get_otc_assets()})
            except Exception as e: return self._json({"otc": [], "error": redact(e)})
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
