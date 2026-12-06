"""Borsa bağlantısı. paper: gerçek veri + sanal emir. testnet/live: Binance USDT-M Futures."""
import logging
from typing import List, Optional

import ccxt

from .config import Config

log = logging.getLogger("btcbot")


def make_exchange(cfg: Config):
    params = {"enableRateLimit": True, "options": {"defaultType": "future"}}
    if cfg.mode in ("testnet", "live"):
        if not cfg.api_key or not cfg.api_secret:
            raise SystemExit("testnet/live modu için BINANCE_API_KEY ve BINANCE_API_SECRET gerekli.")
        params.update({"apiKey": cfg.api_key, "secret": cfg.api_secret})
    ex = ccxt.binanceusdm(params)
    if cfg.mode == "testnet":
        if hasattr(ex, "enable_demo_trading"):
            ex.enable_demo_trading(True)
        else:
            ex.set_sandbox_mode(True)
    return ex


def fetch_closed_candles(ex, symbol: str, timeframe: str, limit: int = 400) -> List[list]:
    """Son (henüz kapanmamış) mumu atarak sadece kapanmış mumları döner."""
    data = ex.fetch_ohlcv(symbol, timeframe, limit=limit + 1)
    tf_ms = ex.parse_timeframe(timeframe) * 1000
    now = ex.milliseconds()
    return [c for c in data if c[0] + tf_ms <= now]


def fetch_history(ex, symbol: str, timeframe: str, since_ms: int) -> List[list]:
    out: List[list] = []
    while True:
        batch = ex.fetch_ohlcv(symbol, timeframe, since=since_ms, limit=1500)
        if not batch:
            break
        out.extend(batch)
        since_ms = batch[-1][0] + 1
        if len(batch) < 2:
            break
    tf_ms = ex.parse_timeframe(timeframe) * 1000
    now = ex.milliseconds()
    return [c for c in out if c[0] + tf_ms <= now]


class LiveBroker:
    """Gerçek emirler. Stop ve hedef borsada reduce-only emir olarak durur,
    böylece bot kapansa bile pozisyon korunur."""

    def __init__(self, ex, cfg: Config):
        self.ex, self.cfg, self.sym = ex, cfg, cfg.symbol
        ex.load_markets()
        try:
            ex.set_margin_mode("isolated", self.sym)
        except Exception as e:  # zaten isolated ise hata verir
            log.debug("margin mode: %s", e)
        ex.set_leverage(cfg.risk.max_leverage, self.sym)

    def balance(self) -> float:
        b = self.ex.fetch_balance()
        return float(b["total"].get("USDT", 0.0))

    def position_qty(self) -> float:
        for p in self.ex.fetch_positions([self.sym]):
            if p.get("symbol") == self.sym:
                return abs(float(p.get("contracts") or 0.0))
        return 0.0

    def amount(self, qty: float) -> float:
        return float(self.ex.amount_to_precision(self.sym, qty))

    def price(self, px: float) -> float:
        return float(self.ex.price_to_precision(self.sym, px))

    def market_open(self, side: str, qty: float) -> float:
        order = self.ex.create_order(self.sym, "market", "buy" if side == "long" else "sell", self.amount(qty))
        fill = order.get("average") or order.get("price")
        if not fill:
            fill = self.ex.fetch_ticker(self.sym)["last"]
        return float(fill)

    def place_exits(self, side: str, qty: float, stop: float, tp: float) -> dict:
        close_side = "sell" if side == "long" else "buy"
        q = self.amount(qty)
        sl = self.ex.create_order(self.sym, "STOP_MARKET", close_side, q, None,
                                  {"stopPrice": self.price(stop), "reduceOnly": True, "workingType": "MARK_PRICE"})
        tpo = self.ex.create_order(self.sym, "TAKE_PROFIT_MARKET", close_side, q, None,
                                   {"stopPrice": self.price(tp), "reduceOnly": True, "workingType": "MARK_PRICE"})
        return {"stop_id": sl["id"], "tp_id": tpo["id"]}

    def move_stop(self, side: str, qty: float, old_id: Optional[str], new_stop: float) -> str:
        close_side = "sell" if side == "long" else "buy"
        if old_id:
            try:
                self.ex.cancel_order(old_id, self.sym)
            except Exception as e:
                log.warning("eski stop iptal edilemedi: %s", e)
        o = self.ex.create_order(self.sym, "STOP_MARKET", close_side, self.amount(qty), None,
                                 {"stopPrice": self.price(new_stop), "reduceOnly": True, "workingType": "MARK_PRICE"})
        return o["id"]

    def cancel_all(self):
        try:
            self.ex.cancel_all_orders(self.sym)
        except Exception as e:
            log.warning("emir iptali: %s", e)
