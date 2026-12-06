"""Pozisyon modeli ve mum bazlı stop / hedef / başa-baş yönetimi (backtest + paper ortak)."""
from dataclasses import dataclass, asdict
from typing import Optional, Tuple

from .config import RiskConfig


@dataclass
class Position:
    side: str
    qty: float
    entry: float
    stop: float
    take_profit: float
    risk_dist: float
    opened_at: int
    breakeven_done: bool = False
    symbol: str = ""
    last_candle: int = 0          # işlenen son mumun zamanı (canlı bot için)

    def to_dict(self):
        return asdict(self)


def open_position(side: str, qty: float, fill: float, stop_dist: float, r: RiskConfig, ts: int,
                  symbol: str = "") -> Position:
    if side == "long":
        stop, tp = fill - stop_dist, fill + stop_dist * r.reward_risk
    else:
        stop, tp = fill + stop_dist, fill - stop_dist * r.reward_risk
    return Position(side, qty, fill, stop, tp, stop_dist, ts, symbol=symbol)


def update_with_candle(pos: Position, candle: list, r: RiskConfig) -> Optional[Tuple[float, str]]:
    """Kapanmış bir mumla pozisyonu günceller. Kapanırsa (çıkış_fiyatı, sebep) döner.
    Muhafazakâr varsayım: aynı mumda hem stop hem hedef görülürse STOP sayılır.
    Gap durumunda çıkış fiyatı mumun açılışıdır."""
    _, o, h, l, _c = candle[:5]
    if pos.side == "long":
        if l <= pos.stop:
            return (min(o, pos.stop), "stop" if not pos.breakeven_done else "breakeven")
        if h >= pos.take_profit:
            return (max(o, pos.take_profit), "target")
        if not pos.breakeven_done and h >= pos.entry + pos.risk_dist * r.breakeven_at_r:
            pos.stop = pos.entry * (1 + r.breakeven_buffer)
            pos.breakeven_done = True
    else:
        if h >= pos.stop:
            return (max(o, pos.stop), "stop" if not pos.breakeven_done else "breakeven")
        if l <= pos.take_profit:
            return (min(o, pos.take_profit), "target")
        if not pos.breakeven_done and l <= pos.entry - pos.risk_dist * r.breakeven_at_r:
            pos.stop = pos.entry * (1 - r.breakeven_buffer)
            pos.breakeven_done = True
    return None


def pnl(pos: Position, exit_price: float, fee: float) -> float:
    gross = (exit_price - pos.entry) * pos.qty if pos.side == "long" else (pos.entry - exit_price) * pos.qty
    fees = (pos.entry + exit_price) * pos.qty * fee
    return gross - fees


def roe(pos: Position, pnl_value: float, leverage: int) -> float:
    """Teminat üzerinden getiri (borsanın gösterdiği ROE %)."""
    margin = pos.entry * pos.qty / max(leverage, 1)
    return pnl_value / margin * 100 if margin > 0 else 0.0


def expired(pos: Position, candle_ts: int, tf_ms: int, r: RiskConfig) -> bool:
    return bool(r.max_hold_hours) and candle_ts + tf_ms - pos.opened_at >= r.max_hold_hours * 3_600_000
