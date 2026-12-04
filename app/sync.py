"""Sincronizacion estricta de velas: 200 cierres, sin duplicados ni huecos, sin fabricar."""
from .models import Candle

def validate(candles, timeframe, server_ts, needed=200):
    """Devuelve (ok: bool, motivo: str, clean: list[Candle])."""
    if not candles: return False, "SIN SEÑAL - MERCADO DESINCRONIZADO (sin velas)", []
    clean=[]; seen=set()
    for raw in candles:
        try:
            c = raw if isinstance(raw, Candle) else Candle(int(raw.get("from") or raw.get("ts") or raw.get("time")),
                float(raw["open"]), float(raw["high"]), float(raw["low"]), float(raw["close"]), float(raw.get("volume",0)))
        except Exception: continue
        if c.ts in seen: continue
        seen.add(c.ts); clean.append(c)
    clean.sort(key=lambda c: c.ts)
    if len(clean) < needed: return False, f"SIN SEÑAL - MERCADO DESINCRONIZADO ({len(clean)}/{needed} velas)", clean
    # huecos: pasos exactos de timeframe
    for a,b in zip(clean, clean[1:]):
        if b.ts - a.ts != timeframe:
            return False, "SIN SEÑAL - MERCADO DESINCRONIZADO (hueco/duplicado)", clean
    if server_ts is None:
        return False, "SIN SEÑAL - MERCADO DESINCRONIZADO (sin timestamp de servidor)", clean
    last=clean[-1]
    # la ultima vela debe estar cerrada segun reloj del servidor, nunca local
    if server_ts < last.ts + timeframe:
        return False, "SIN SEÑAL - VELA ABIERTA (esperando cierre del servidor)", clean
    return True, "Sincronizado", clean[-needed:]
