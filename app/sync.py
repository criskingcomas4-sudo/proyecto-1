"""Sincronizacion de velas OTC: sin duplicados, sin fabricar. La vela abierta se descarta (no se analiza)."""
from .models import Candle

def validate(candles, timeframe, server_ts, needed=200, min_ok=50):
    if not candles: return False, "SIN SEÑAL - MERCADO DESINCRONIZADO (sin velas)", []
    clean=[]; seen=set()
    for raw in candles:
        try:
            c = raw if isinstance(raw, Candle) else Candle(int(raw.get("from") or raw.get("ts") or raw.get("time")), float(raw["open"]), float(raw["high"]), float(raw["low"]), float(raw["close"]), float(raw.get("volume",0)))
        except Exception: continue
        if c.ts in seen: continue
        seen.add(c.ts); clean.append(c)
    clean.sort(key=lambda c: c.ts)
    if server_ts is not None:
        # descarta la vela aun abierta segun reloj del servidor (nunca reloj local)
        clean=[c for c in clean if server_ts >= c.ts + timeframe]
    if len(clean) < min_ok: return False, f"SIN SEÑAL - MERCADO DESINCRONIZADO ({len(clean)} velas cerradas, minimo {min_ok})", clean
    # sufijo contiguo mas largo (tolera huecos antiguos en OTC)
    suf=[clean[-1]]
    for a,b in zip(reversed(clean[:-1]), reversed(clean[1:])):
        if b.ts - a.ts == timeframe: suf.append(a)
        else: break
    suf.reverse()
    if len(suf) < min_ok: return False, "SIN SEÑAL - MERCADO DESINCRONIZADO (hueco en velas recientes)", suf
    return True, "Sincronizado", suf[-needed:]
