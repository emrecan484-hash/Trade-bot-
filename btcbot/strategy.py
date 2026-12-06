"""Trend takip stratejisi (4 saatlik mum, geniş stop).

LONG : fiyat > EMA200 (ana trend yukarı) VE EMA21, EMA55'i yukarı keser VE RSI < 70
SHORT: fiyat < EMA200 (ana trend aşağı) VE EMA21, EMA55'i aşağı keser VE RSI > 30
Sinyaller sadece KAPANMIŞ mumlarda üretilir (repaint yok).
"""
from dataclasses import dataclass
from typing import List, Optional

from .config import StrategyConfig, RiskConfig
from .indicators import ema, rsi, atr

# OHLCV satırı: [timestamp_ms, open, high, low, close, volume]


@dataclass
class Signal:
    side: str          # "long" | "short"
    entry: float       # sinyal anındaki kapanış (referans)
    stop_dist: float   # stop mesafesi (fiyat birimi)
    atr: float


def compute_indicators(candles: List[list], s: StrategyConfig) -> dict:
    highs = [c[2] for c in candles]
    lows = [c[3] for c in candles]
    closes = [c[4] for c in candles]
    return {
        "close": closes,
        "fast": ema(closes, s.ema_fast),
        "slow": ema(closes, s.ema_slow),
        "trend": ema(closes, s.ema_trend),
        "rsi": rsi(closes, s.rsi_period),
        "atr": atr(highs, lows, closes, s.atr_period),
    }


def signal_at(ind: dict, i: int, s: StrategyConfig, r: RiskConfig) -> Optional[Signal]:
    if i < 1:
        return None
    f, sl, tr, rs, a = ind["fast"], ind["slow"], ind["trend"], ind["rsi"], ind["atr"]
    if None in (f[i], f[i - 1], sl[i], sl[i - 1], tr[i], rs[i], a[i]):
        return None
    price, cur_atr = ind["close"][i], a[i]
    if cur_atr / price < s.min_atr_pct:
        return None
    cross_up = f[i - 1] <= sl[i - 1] and f[i] > sl[i]
    cross_dn = f[i - 1] >= sl[i - 1] and f[i] < sl[i]
    # Stop: ATR tabanlı ama en az min_stop_pct; max_stop_pct'yi aşan aşırı oynak piyasada işlem yok.
    dist = max(cur_atr * r.stop_atr_mult, price * r.min_stop_pct)
    if dist > price * r.max_stop_pct:
        return None
    if cross_up and price > tr[i] and rs[i] < s.rsi_long_max:
        return Signal("long", price, dist, cur_atr)
    if cross_dn and price < tr[i] and rs[i] > s.rsi_short_min:
        return Signal("short", price, dist, cur_atr)
    return None


def generate_signal(candles: List[list], s: StrategyConfig, r: RiskConfig) -> Optional[Signal]:
    """candles: sadece kapanmış mumlar. Son mum için sinyal döner."""
    if len(candles) < s.ema_trend + 2:
        return None
    return signal_at(compute_indicators(candles, s), len(candles) - 1, s, r)
