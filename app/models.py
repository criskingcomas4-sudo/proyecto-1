from dataclasses import dataclass, field, asdict
from typing import Optional

@dataclass
class Candle:
    ts: int  # timestamp servidor (inicio vela)
    open: float; high: float; low: float; close: float; volume: float = 0.0
    @property
    def body(self): return abs(self.close - self.open)
    @property
    def range(self): return self.high - self.low
    @property
    def upper_wick(self): return self.high - max(self.open, self.close)
    @property
    def lower_wick(self): return min(self.open, self.close) - self.low
    def to_dict(self): return asdict(self)

@dataclass
class Signal:
    ts: int; asset: str; timeframe: int; direction: str  # CALL/PUT
    confidence: float; entry_price: float; expiry_ts: int
    reasons: list = field(default_factory=list)
    contradictions: list = field(default_factory=list)
    ai_decision: str = "ESPERAR"; ai_reason: str = ""
    result: Optional[str] = None  # WIN/LOSS/pending
    score: float = 0.0
    def to_dict(self): return asdict(self)
