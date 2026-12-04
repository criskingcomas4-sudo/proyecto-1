# SCANNER NEURAL DE MERCADO IA — APEX Rejection AI
Interfaz fiel a APEX V2 (fondo negro-azulado, paneles azul oscuro, verdes CALL / rojos PUT / morados IA), motor propio, IQ Option (DEMO por defecto) e IA GLM configurable.

## Instalación
```bash
pip install -r requirements.txt   # iqoptionapi opcional; sin él: SIN SEÑAL - DESINCRONIZADO
cp config.example.json config.local.json
python3 -m app.server             # http://127.0.0.1:8000
```
## Uso
1. Panel **IQ Option**: email/password, modo DEMO, CONECTAR. Sin credenciales no se fabrican velas.
2. Panel **IA**: API URL + API KEY (oculta, `config.local.json` 0600, nunca en logs) + MODEL GLM → GUARDAR → PROBAR.
3. La sala muestra activo M1/M5, temporizador (servidor), señal CALL/PUT o SIN SEÑAL, confianza (puntuación técnica ≤95, no probabilidad), historial y estadísticas reales.
## Pruebas
```bash
python3 tests/test_core.py
```
## Arquitectura
`app/config.py` (seguridad) · `iqoption.py` · `sync.py` (200 velas, sin huecos/duplicados, cierre por servidor) · `engine.py` (EMA/RSI/ATR, Fibonacci 38.2/50/61.8, BOS/CHoCH, liquidez, mechas) · `strategy.py` (puntuación multi-factor) · `ai_client.py` (GLM vía Deploy, formato OpenAI-compatible configurable) · `history.py` (SQLite) · `server.py` · `static/index.html`

> Nota IQ Option: la librería disponible es `iqoptionapi` (no oficial). Operaciones reales nunca automáticas: solo DEMO al conectar hasta que el usuario cambie el modo manualmente.
