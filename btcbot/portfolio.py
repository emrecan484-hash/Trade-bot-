"""Portföy seviyesinde giriş kuralları (backtest ve canlı bot ortak kullanır)."""
from typing import Dict, List, Tuple

from .config import PortfolioConfig
from .strategy import Signal


def select_entries(candidates: List[Tuple[str, Signal]], open_positions: Dict[str, object],
                   p: PortfolioConfig) -> List[Tuple[str, Signal]]:
    """candidates: (sembol, sinyal) — öncelik sırasına göre (likiditesi yüksek önce).
    Pozisyon limiti, yön limiti ve coin başına tek pozisyon kurallarını uygular."""
    longs = sum(1 for x in open_positions.values() if x.side == "long")
    shorts = len(open_positions) - longs
    chosen = []
    for sym, sig in candidates:
        if sym in open_positions or any(sym == c[0] for c in chosen):
            continue
        if len(open_positions) + len(chosen) >= p.max_positions:
            break
        if sig.side == "long" and longs >= p.max_same_direction:
            continue
        if sig.side == "short" and shorts >= p.max_same_direction:
            continue
        chosen.append((sym, sig))
        if sig.side == "long":
            longs += 1
        else:
            shorts += 1
    return chosen
