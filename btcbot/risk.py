"""Risk yönetimi: pozisyon büyüklüğü ve işlem kilitleri."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from .config import RiskConfig


def position_size(balance: float, entry: float, stop: float, r: RiskConfig) -> float:
    """Stopa takılırsa tam olarak balance * risk_per_trade kaybedilecek miktar (BTC).
    Pozisyon değeri, kaldıraç sınırını aşmayacak şekilde kırpılır."""
    dist = abs(entry - stop)
    if dist <= 0 or balance <= 0:
        return 0.0
    # Güvenlik: stop, likidasyon mesafesinin (~1/kaldıraç) en az %20 içinde olmalı.
    if dist / entry >= 0.8 / r.max_leverage:
        return 0.0
    qty = balance * r.risk_per_trade / dist
    max_notional = balance * min(r.max_position_notional_pct, r.max_leverage)
    return min(qty, max_notional / entry)


@dataclass
class RiskGuard:
    cfg: RiskConfig
    day: Optional[str] = None
    day_start_balance: float = 0.0
    consecutive_losses: int = 0
    paused_until: Optional[datetime] = None
    log: list = field(default_factory=list)

    def _roll_day(self, now: datetime, balance: float):
        d = now.strftime("%Y-%m-%d")
        if d != self.day:
            self.day, self.day_start_balance = d, balance

    def can_trade(self, now: datetime, balance: float) -> bool:
        self._roll_day(now, balance)
        if self.paused_until and now < self.paused_until:
            return False
        if self.day_start_balance > 0:
            dd = (self.day_start_balance - balance) / self.day_start_balance
            if dd >= self.cfg.max_daily_loss:
                return False
        return True

    def on_trade_closed(self, now: datetime, pnl: float):
        if pnl < 0:
            self.consecutive_losses += 1
            if self.consecutive_losses >= self.cfg.max_consecutive_losses:
                self.paused_until = now + timedelta(hours=self.cfg.cooldown_hours)
                self.consecutive_losses = 0
        else:
            self.consecutive_losses = 0


def utc(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
