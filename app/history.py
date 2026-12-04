import sqlite3, threading, json
from pathlib import Path
DB=Path(__file__).resolve().parent.parent/"signals.db"; _lock=threading.Lock()
def init():
    with _lock, sqlite3.connect(DB) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS signals(id INTEGER PRIMARY KEY, ts INT, asset TEXT,
          timeframe INT, direction TEXT, confidence REAL, score REAL, entry REAL, expiry INT,
          result TEXT, reasons TEXT, contradictions TEXT, ai TEXT)""")
def add(s):
    init()
    with _lock, sqlite3.connect(DB) as c:
        c.execute("INSERT INTO signals(ts,asset,timeframe,direction,confidence,score,entry,expiry,result,reasons,contradictions,ai) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
          (s.ts,s.asset,s.timeframe,s.direction,s.confidence,s.score,s.entry_price,s.expiry_ts,s.result or "pending",
           json.dumps(s.reasons),json.dumps(s.contradictions),s.ai_decision))
def list_signals(limit=100):
    init()
    with _lock, sqlite3.connect(DB) as c:
        c.row_factory=sqlite3.Row
        rows=c.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    return [dict(r) for r in rows]
def resolve_pending(asset, tf, close_price, server_ts):
    """Resuelve senales expiradas comparando cierre vs entrada."""
    init(); n=0
    with _lock, sqlite3.connect(DB) as c:
        rows=c.execute("SELECT * FROM signals WHERE result='pending' AND asset=? AND timeframe=? AND expiry<=?",(asset,tf,server_ts)).fetchall()
        for r in rows:
            win = (close_price>r[7]) if r[4]=="CALL" else (close_price<r[7])
            c.execute("UPDATE signals SET result=? WHERE id=?",("WIN" if win else "LOSS",r[0])); n+=1
    return n
def stats():
    rows=list_signals(100000); done=[r for r in rows if r["result"] in ("WIN","LOSS")]
    wins=sum(1 for r in done if r["result"]=="WIN")
    by_asset={}; by_tf={}
    for r in done:
        by_asset[r["asset"]]=by_asset.get(r["asset"],[0,0]); by_asset[r["asset"]][0]+=1; by_asset[r["asset"]][1]+= (r["result"]=="WIN")
        by_tf[str(r["timeframe"])]=by_tf.get(str(r["timeframe"]),[0,0]); by_tf[str(r["timeframe"])][0]+=1; by_tf[str(r["timeframe"])][1]+= (r["result"]=="WIN")
    streak=max_streak=0
    for r in reversed(done):
        streak=streak+1 if (r["result"]=="WIN" and streak>0) or (streak==0 and r["result"]=="WIN") else (streak+1 if r["result"]!="WIN" and streak<0 else (1 if r["result"]=="WIN" else -1))
        max_streak=max(max_streak,abs(streak))
    return {"total":len(rows),"call":sum(1 for r in rows if r["direction"]=="CALL"),"put":sum(1 for r in rows if r["direction"]=="PUT"),
      "wins":wins,"losses":len(done)-wins,"win_rate":round(100*wins/len(done),1) if done else 0.0,
      "by_asset":by_asset,"by_timeframe":by_tf,"max_streak":max_streak}
