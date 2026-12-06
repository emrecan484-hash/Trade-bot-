"""Coin evreni: tüm USDT-M perpetual'lar içinden likit olanları seçer."""
import logging
from typing import List

from .config import PortfolioConfig

log = logging.getLogger("btcbot")


def build_universe(ex, p: PortfolioConfig) -> List[str]:
    if p.fixed_symbols:
        return list(p.fixed_symbols)
    markets = ex.load_markets()
    perps = [m["symbol"] for m in markets.values()
             if m.get("swap") and m.get("linear") and m.get("quote") == "USDT"
             and m.get("settle") == "USDT" and m.get("active", True)
             and m.get("base") not in p.exclude]
    tickers = ex.fetch_tickers(perps)
    vol = []
    for s in perps:
        t = tickers.get(s) or {}
        qv = t.get("quoteVolume") or 0.0
        if qv >= p.min_quote_volume:
            vol.append((qv, s))
    vol.sort(reverse=True)
    universe = [s for _, s in vol[:p.universe_size]]
    log.info("Coin evreni güncellendi (%d coin): %s", len(universe),
             ", ".join(s.split("/")[0] for s in universe))
    return universe
