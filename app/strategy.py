"""APEX Rejection AI: puntuacion dinamica. Ninguna condicion aislada genera senal."""
def evaluate(tech, ai=None, min_score=55):
    st, wk, fib, liq = tech["structure"], tech["wicks"], tech["fibonacci"], tech["liquidity"]
    scores={"CALL":0.0,"PUT":0.0}; reasons={"CALL":[],"PUT":[]}; contra={"CALL":[],"PUT":[]}
    # Rechazos de mecha
    if wk["pin_bull"] or wk["lower_ratio"]>=0.55:
        scores["CALL"]+=25; reasons["CALL"].append("Rechazo mecha inferior")
    if wk["pin_bear"] or wk["upper_ratio"]>=0.55:
        scores["PUT"]+=25; reasons["PUT"].append("Rechazo mecha superior")
    if wk["micro_reject_low"]>=2: scores["CALL"]+=8; reasons["CALL"].append("Micro-rechazos consecutivos bajistas")
    if wk["micro_reject_up"]>=2: scores["PUT"]+=8; reasons["PUT"].append("Micro-rechazos consecutivos alcistas")
    # Liquidez
    if liq["sweep_bullish"]: scores["CALL"]+=20; reasons["CALL"].append("Barrido de liquidez bajista")
    if liq["sweep_bearish"]: scores["PUT"]+=20; reasons["PUT"].append("Barrido de liquidez alcista")
    # Fibonacci en zona
    if fib["zone"] is not None:
        if tech["direction"]=="CALL": scores["CALL"]+=15; reasons["CALL"].append(f"Confluencia Fib {fib['zone']}")
        if tech["direction"]=="PUT": scores["PUT"]+=15; reasons["PUT"].append(f"Confluencia Fib {fib['zone']}")
    # Estructura / tendencia
    if st["trend"]=="ALCISTA" and st["bos"]=="BOS_ALCISTA": scores["CALL"]+=15; reasons["CALL"].append("Estructura alcista + BOS")
    if st["trend"]=="BAJISTA" and st["bos"]=="BOS_BAJISTA": scores["PUT"]+=15; reasons["PUT"].append("Estructura bajista + BOS")
    if st["choch"]: contra["CALL"].append(st["choch"]); contra["PUT"].append(st["choch"])
    # RSI extremo como confirmacion leve
    if tech["rsi"] is not None:
        if tech["rsi"]<35: scores["CALL"]+=5
        if tech["rsi"]>65: scores["PUT"]+=5
    # IA: solo valida; no crea senal por si sola
    ai_dir=(ai or {}).get("decision","ESPERAR")
    if ai_dir in ("CALL","PUT"): scores[ai_dir]+=15; reasons[ai_dir].append("Validacion IA GLM")
    if ai_dir=="ESPERAR" and ai: contra["CALL"].append("IA: ESPERAR"); contra["PUT"].append("IA: ESPERAR")
    direction="ESPERAR"; best=max(scores, key=scores.get)
    if scores[best]>=min_score and scores[best]-scores["PUT" if best=="CALL" else "CALL"]>=15:
        direction=best
    confidence=round(min(95.0, scores[best])) if direction!="ESPERAR" else 0.0  # techo 95: puntuacion, no probabilidad
    return {"direction":direction,"score":round(scores[best],1),"confidence":confidence,
            "reasons":reasons[direction] if direction!="ESPERAR" else [],
            "contradictions":contra[direction] if direction!="ESPERAR" else [],
            "scores":scores}
