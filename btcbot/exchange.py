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
    """Gerçek emirler (çoklu coin). Stop ve hedef borsada reduce-only emir olarak durur,
    böylece bot kapansa bile pozisyonlar korunur."""

    def __init__(self, ex, cfg: Config):
        self.ex, self.cfg = ex, cfg
        self._prepared = set()
        ex.load_markets()

    def prepare(self, sym: str):
        if sym in self._prepared:
            return
        try:
            self.ex.set_margin_mode("isolated", sym)
        except Exception as e:  # zaten isolated ise hata verir
            log.debug("margin mode %s: %s", sym, e)
        try:
            self.ex.set_leverage(self.cfg.risk.max_leverage, sym)
        except Exception as e:
            # Bazı coinlerde 20x yok. Risk değişmez (büyüklük risk hesabından gelir), sadece teminat artar.
            log.warning("%s %dx kaldıraç ayarlanamadı: %s", sym, self.cfg.risk.max_leverage, e)
        self._prepared.add(sym)

    def balance(self) -> float:
        b = self.ex.fetch_balance()
        return float(b["total"].get("USDT", 0.0))

    def open_symbols(self) -> set:
        """Borsada şu an açık pozisyonu olan semboller."""
        out = set()
        for p in self.ex.fetch_positions():
            if abs(float(p.get("contracts") or 0.0)) > 0:
                out.add(p["symbol"])
        return out

    def amount(self, sym: str, qty: float) -> float:
        try:
            return float(self.ex.amount_to_precision(sym, qty))
        except Exception:          # minimum miktarın altında
            return 0.0

    def min_notional_ok(self, sym: str, qty: float, price: float) -> bool:
        lim = (self.ex.market(sym).get("limits") or {})
        min_cost = ((lim.get("cost") or {}).get("min")) or 5.0
        min_amt = ((lim.get("amount") or {}).get("min")) or 0.0
        return qty >= min_amt and qty * price >= min_cost

    def price(self, sym: str, px: float) -> float:
        return float(self.ex.price_to_precision(sym, px))

    def market_open(self, sym: str, side: str, qty: float) -> float:
        self.prepare(sym)
        order = self.ex.create_order(sym, "market", "buy" if side == "long" else "sell", self.amount(sym, qty))
        fill = order.get("average") or order.get("price")
        if not fill:
            fill = self.ex.fetch_ticker(sym)["last"]
        return float(fill)

    def _exit_order(self, sym, kind, side, qty, trigger):
        close_side = "sell" if side == "long" else "buy"
        return self.ex.create_order(sym, kind, close_side, self.amount(sym, qty), None,
                                    {"stopPrice": self.price(sym, trigger), "reduceOnly": True,
                                     "workingType": "MARK_PRICE"})

    def place_exits(self, sym: str, side: str, qty: float, stop: float, tp: float) -> dict:
        sl = self._exit_order(sym, "STOP_MARKET", side, qty, stop)
        tpo = self._exit_order(sym, "TAKE_PROFIT_MARKET", side, qty, tp)
        return {"stop_id": sl["id"], "tp_id": tpo["id"]}

    def move_stop(self, sym: str, side: str, qty: float, old_id: Optional[str], new_stop: float) -> str:
        # Önce yeni stopu koy, sonra eskisini iptal et: arada pozisyon korumasız kalmaz.
        o = self._exit_order(sym, "STOP_MARKET", side, qty, new_stop)
        if old_id:
            try:
                self.ex.cancel_order(old_id, sym)
            except Exception as e:
                log.warning("%s eski stop iptal edilemedi: %s", sym, e)
        return o["id"]

    def close_market(self, sym: str, side: str, qty: float):
        close_side = "sell" if side == "long" else "buy"
        self.ex.create_order(sym, "market", close_side, self.amount(sym, qty), None, {"reduceOnly": True})

    def cancel_all(self, sym: str):
        try:
            self.ex.cancel_all_orders(sym)
        except Exception as e:
            log.warning("%s emir iptali: %s", sym, e)
