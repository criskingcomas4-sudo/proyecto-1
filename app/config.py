"""Configuración segura: fichero local con permisos 0600, clave nunca en logs ni en GET."""
import json, os, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config.local.json"
_lock = threading.Lock()
DEFAULTS = {
    "iq": {"email": "", "password": "", "mode": "DEMO", "asset": "EURUSD", "timeframes": [60, 300]},
    "ai": {"api_url": "", "api_key": "", "model": "", "temperature": 0.2, "enabled": False},
    "scanner": {"min_score": 55, "min_confidence": 50, "candles_needed": 200, "poll_seconds": 1,
                "otc_only": False, "include_forex": True, "batch_size": 4, "candle_timeout": 4, "assets": []},
}

def _load():
    if not CONFIG_FILE.exists():
        return json.loads(json.dumps(DEFAULTS))
    try:
        data = json.loads(CONFIG_FILE.read_text())
    except Exception:
        return json.loads(json.dumps(DEFAULTS))
    out = json.loads(json.dumps(DEFAULTS))
    for k, v in data.items():
        if isinstance(v, dict):
            out.setdefault(k, {}).update(v)
        else:
            out[k] = v
    return out

def get_config():
    with _lock:
        return _load()

def save_config(patch: dict):
    """Patch parcial. Si api_key/password vienen vacíos no se borran."""
    with _lock:
        cfg = _load()
        for section, values in (patch or {}).items():
            if isinstance(values, dict):
                for k, v in values.items():
                    if k in ("api_key", "password") and (v is None or v == ""):
                        continue
                    cfg.setdefault(section, {})[k] = v
            else:
                cfg[section] = values
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2))
        os.chmod(tmp, 0o600)
        tmp.replace(CONFIG_FILE)
        os.chmod(CONFIG_FILE, 0o600)
        return cfg

def public_config():
    cfg = get_config()
    pub = json.loads(json.dumps(cfg))
    # Ocultar secretos: solo indicar si existen
    pub["ai"]["api_key"] = "***" if cfg["ai"].get("api_key") else ""
    pub["ai"]["api_key_configured"] = bool(cfg["ai"].get("api_key"))
    pub["iq"]["password"] = "***" if cfg["iq"].get("password") else ""
    pub["iq"]["password_configured"] = bool(cfg["iq"].get("password"))
    return pub

def redact(text: str) -> str:
    cfg = get_config()
    out = str(text or "")
    for secret in (cfg["ai"].get("api_key"), cfg["iq"].get("password")):
        if secret:
            out = out.replace(secret, "***")
    return out
