"""Canlı döngü: her kapanan mumda pozisyonu yönetir, yeni sinyal arar."""
import json
import logging
import os
import time
from typing import Optional

from .config import Config
from .exchange import make_exchange, fetch_closed_candles, LiveBroker
from .position import Position, open_position, update_with_candle, pnl
from .risk import RiskGuard, position_size, utc
from .strategy import generate_signal

log = logging.getLogger("btcbot")
STATE_FILE = "state.json"


class Bot:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.ex = make_exchange(cfg)
        self.live = cfg.mode in ("testnet", "live")
        self.broker = LiveBroker(self.ex, cfg) if self.live else None
        self.guard = RiskGuard(cfg.risk)
        self.paper_balance = cfg.paper_balance
        self.pos: Optional[Position] = None
        self.order_ids: dict = {}
        self.last_ts = 0
        self._load()

    # --- durum kaydı (yeniden başlatmada pozisyonu unutmamak için) ---
    def _save(self):
        with open(STATE_FILE, "w") as f:
            json.dump({"pos": self.pos.to_dict() if self.pos else None, "order_ids": self.order_ids,
                       "paper_balance": self.paper_balance, "last_ts": self.last_ts,
                       "mode": self.cfg.mode}, f, indent=2)

    def _load(self):
        if not os.path.exists(STATE_FILE):
            return
        with open(STATE_FILE) as f:
            st = json.load(f)
        if st.get("mode") != self.cfg.mode:
            log.warning("state.json farklı moda ait (%s), yok sayılıyor.", st.get("mode"))
            return
        self.pos = Position(**st["pos"]) if st.get("pos") else None
        self.order_ids = st.get("order_ids", {})
        self.paper_balance = st.get("paper_balance", self.paper_balance)
        self.last_ts = st.get("last_ts", 0)

    def balance(self) -> float:
        return self.broker.balance() if self.live else self.paper_balance

    def _closed(self, ts: int, exit_px: float, reason: str):
        p = pnl(self.pos, exit_px, self.cfg.taker_fee)
        if not self.live:
            self.paper_balance += p
        self.guard.on_trade_closed(utc(ts), p)
        log.info("POZİSYON KAPANDI %s | sebep=%s giriş=%.1f çıkış=%.1f PnL=%.2f USDT | bakiye=%.2f",
                 self.pos.side, reason, self.pos.entry, exit_px, p, self.balance())
        self.pos, self.order_ids = None, {}

    def manage(self, candle: list):
        if not self.pos or candle[0] < self.pos.opened_at:
            return
        if self.live:
            if self.broker.position_qty() == 0:   # borsadaki stop/hedef tetiklendi
                self.broker.cancel_all()
                self._closed(candle[0], candle[4], "exchange-exit")
                return
            was_be = self.pos.breakeven_done
            update_with_candle(self.pos, candle, self.cfg.risk)
            if self.pos.breakeven_done and not was_be:
                self.order_ids["stop_id"] = self.broker.move_stop(
                    self.pos.side, self.pos.qty, self.order_ids.get("stop_id"), self.pos.stop)
                log.info("Stop başa-baş seviyesine çekildi: %.1f", self.pos.stop)
        else:
            out = update_with_candle(self.pos, candle, self.cfg.risk)
            if out:
                px, reason = out
                px *= (1 - self.cfg.slippage) if self.pos.side == "long" else (1 + self.cfg.slippage)
                self._closed(candle[0], px, reason)

    def try_enter(self, candles: list, now_ms: int):
        bal = self.balance()
        if not self.guard.can_trade(utc(now_ms), bal):
            return
        sig = generate_signal(candles, self.cfg.strategy, self.cfg.risk)
        if not sig:
            return
        ref = candles[-1][4]
        stop_px = ref - sig.stop_dist if sig.side == "long" else ref + sig.stop_dist
        qty = position_size(bal, ref, stop_px, self.cfg.risk)
        if self.live:
            qty = self.broker.amount(qty)
        if qty <= 0:
            log.info("Sinyal var ama pozisyon büyüklüğü minimumun altında.")
            return
        if self.live:
            fill = self.broker.market_open(sig.side, qty)
        else:
            fill = ref * ((1 + self.cfg.slippage) if sig.side == "long" else (1 - self.cfg.slippage))
        entry_candle_ts = candles[-1][0] + self.ex.parse_timeframe(self.cfg.strategy.timeframe) * 1000
        self.pos = open_position(sig.side, qty, fill, sig.stop_dist, self.cfg.risk, entry_candle_ts)
        if self.live:
            self.order_ids = self.broker.place_exits(sig.side, qty, self.pos.stop, self.pos.take_profit)
        log.info("POZİSYON AÇILDI %s qty=%.4f BTC giriş=%.1f stop=%.1f hedef=%.1f (risk≈%.2f USDT)",
                 sig.side.upper(), qty, fill, self.pos.stop, self.pos.take_profit, qty * sig.stop_dist)

    def step(self):
        s = self.cfg.strategy
        candles = fetch_closed_candles(self.ex, self.cfg.symbol, s.timeframe, limit=s.ema_trend + 150)
        if not candles or candles[-1][0] == self.last_ts:
            return
        last = candles[-1]
        self.last_ts = last[0]
        self.manage(last)
        if self.pos is None:
            self.try_enter(candles, self.ex.milliseconds())
        self._save()

    def run(self):
        log.info("Bot başladı | mod=%s sembol=%s tf=%s bakiye=%.2f USDT",
                 self.cfg.mode, self.cfg.symbol, self.cfg.strategy.timeframe, self.balance())
        while True:
            try:
                self.step()
            except KeyboardInterrupt:
                raise
            except Exception as e:
                log.exception("Döngü hatası: %s", e)
            time.sleep(self.cfg.poll_seconds)
