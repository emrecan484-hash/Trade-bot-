"""Coin evreni: tüm USDT-M perpetual'lar içinden likit olanları seçer."""
import logging
from typing import List

from .config import PortfolioConfig

log = logging.getLogger("btcbot")


def is_crypto(m: dict, p: PortfolioConfig) -> bool:
    """Hisse, emtia ve fon vadelilerini eler. Binance borsa bilgisinde underlyingType
    alanı varsa ve 'COIN' değilse coin sayılmaz."""
    if m.get("base") in p.non_crypto:
        return False
    info = m.get("info") or {}
    ut = str(info.get("underlyingType") or "").upper()
    if ut and ut != "COIN":
        return False
    subs = [str(x).upper() for x in (info.get("underlyingSubType") or [])]
    if any(x in ("STOCK", "EQUITY", "COMMODITY", "TRADFI", "ETF", "METAL") for x in subs):
        return False
    return True


def build_universe(ex, p: PortfolioConfig) -> List[str]:
    if p.fixed_symbols:
        return list(p.fixed_symbols)
    markets = ex.load_markets()
    perps = [m["symbol"] for m in markets.values()
             if m.get("swap") and m.get("linear") and m.get("quote") == "USDT"
             and m.get("settle") == "USDT" and m.get("active", True)
             and m.get("base") not in p.exclude and is_crypto(m, p)]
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
