"""Canlı döngü (çoklu coin): her kapanan mumda tüm coinleri tarar, pozisyonları yönetir,
portföy kurallarına uyan yeni pozisyonları kendisi açar. Kullanıcı onayı beklemez."""
import json
import logging
import os
import time
from typing import Dict, List, Optional

from .config import Config
from .exchange import make_exchange, fetch_closed_candles, LiveBroker
from .portfolio import select_entries
from .position import Position, open_position, update_with_candle, pnl, roe, expired
from .risk import RiskGuard, position_size, utc
from .scanner import build_universe
from .strategy import generate_signal

log = logging.getLogger("btcbot")


class Bot:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.ex = make_exchange(cfg)
        self.live = cfg.mode in ("testnet", "live")
        self.broker = LiveBroker(self.ex, cfg) if self.live else None
        self.guard = RiskGuard(cfg.risk)
        self.paper_balance = cfg.paper_balance
        self.positions: Dict[str, Position] = {}
        self.order_ids: Dict[str, dict] = {}
        self.universe: List[str] = []
        self.universe_ts = 0
        self.last_bar = 0
        self.state_file = f"state_{cfg.mode}_{cfg.profile}.json"
        self._load()

    # --- durum kaydı (yeniden başlatmada pozisyonları unutmamak için) ---
    def _save(self):
        tmp = self.state_file + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"mode": self.cfg.mode, "paper_balance": self.paper_balance,
                       "positions": {k: v.to_dict() for k, v in self.positions.items()},
                       "order_ids": self.order_ids, "last_bar": self.last_bar,
                       "consecutive_losses": self.guard.consecutive_losses,
                       "paused_until": self.guard.paused_until.isoformat() if self.guard.paused_until else None},
                      f, indent=2)
        os.replace(tmp, self.state_file)

    def _load(self):
        if not os.path.exists(self.state_file):
            return
        with open(self.state_file) as f:
            st = json.load(f)
        if st.get("mode") != self.cfg.mode or "positions" not in st:
            log.warning("state.json bu moda/sürüme ait değil, yok sayılıyor.")
            return
        from datetime import datetime
        self.positions = {k: Position(**v) for k, v in st["positions"].items()}
        self.order_ids = st.get("order_ids", {})
        self.paper_balance = st.get("paper_balance", self.paper_balance)
        self.last_bar = st.get("last_bar", 0)
        self.guard.consecutive_losses = st.get("consecutive_losses", 0)
        if st.get("paused_until"):
            self.guard.paused_until = datetime.fromisoformat(st["paused_until"])
        if self.positions:
            log.info("Kayıtlı %d açık pozisyon yüklendi: %s", len(self.positions), ", ".join(self.positions))

    def balance(self) -> float:
        return self.broker.balance() if self.live else self.paper_balance

    def _tf_ms(self) -> int:
        return self.ex.parse_timeframe(self.cfg.strategy.timeframe) * 1000

    def _refresh_universe(self):
        now = self.ex.milliseconds()
        if self.universe and now - self.universe_ts < self.cfg.portfolio.universe_refresh_hours * 3_600_000:
            return
        self.universe = build_universe(self.ex, self.cfg.portfolio)
        self.universe_ts = now

    def _closed(self, sym: str, ts: int, exit_px: float, reason: str):
        pos = self.positions[sym]
        p = pnl(pos, exit_px, self.cfg.taker_fee)
        if not self.live:
            self.paper_balance += p
        self.guard.on_trade_closed(utc(ts), p)
        log.info("KAPANDI %-14s %-5s sebep=%-9s giriş=%g çıkış=%g PnL=%+.2f USDT ROE=%+.1f%% | bakiye=%.2f",
                 sym, pos.side, reason, pos.entry, exit_px, p, roe(pos, p, self.cfg.risk.max_leverage),
                 self.balance())
        del self.positions[sym]
        self.order_ids.pop(sym, None)

    # --- pozisyon yönetimi ---
    def manage(self, candles_by_sym: Dict[str, list]):
        exchange_open = self.broker.open_symbols() if (self.live and self.positions) else set()
        for sym in list(self.positions):
            pos = self.positions[sym]
            candles = candles_by_sym.get(sym)
            if candles is None:
                candles = fetch_closed_candles(self.ex, sym, self.cfg.strategy.timeframe, limit=5)
            new = [c for c in candles if c[0] >= pos.opened_at and c[0] > pos.last_candle]
            if self.live:
                if sym not in exchange_open:          # borsadaki stop/hedef tetiklendi
                    self.broker.cancel_all(sym)
                    last_px = candles[-1][4] if candles else pos.entry
                    self._closed(sym, self.ex.milliseconds(), last_px, "borsa")
                    continue
                was_be = pos.breakeven_done
                for c in new:
                    update_with_candle(pos, c, self.cfg.risk)
                if pos.breakeven_done and not was_be:
                    ids = self.order_ids.setdefault(sym, {})
                    ids["stop_id"] = self.broker.move_stop(sym, pos.side, pos.qty, ids.get("stop_id"), pos.stop)
                    log.info("%s stop başa-baş seviyesine çekildi: %g", sym, pos.stop)
            else:
                for c in new:
                    out = update_with_candle(pos, c, self.cfg.risk)
                    if out:
                        px, reason = out
                        px *= (1 - self.cfg.slippage) if pos.side == "long" else (1 + self.cfg.slippage)
                        self._closed(sym, c[0], px, reason)
                        break
            if sym in self.positions and new:
                pos.last_candle = new[-1][0]
            if sym in self.positions and candles and expired(pos, candles[-1][0], self._tf_ms(), self.cfg.risk):
                px = candles[-1][4]
                if self.live:
                    try:
                        self.broker.close_market(sym, pos.side, pos.qty)
                    except Exception as e:
                        log.error("%s süre dolumu kapatma hatası: %s", sym, e)
                        continue
                    self.broker.cancel_all(sym)
                else:
                    px *= (1 - self.cfg.slippage) if pos.side == "long" else (1 + self.cfg.slippage)
                self._closed(sym, candles[-1][0], px, "süre")

    # --- yeni giriş ---
    def scan_and_enter(self, candles_by_sym: Dict[str, list]):
        now = self.ex.milliseconds()
        bal = self.balance()
        if not self.guard.can_trade(utc(now), bal):
            log.info("Risk kilidi aktif (günlük limit veya mola), yeni pozisyon açılmıyor.")
            return
        cands = []
        for sym in self.universe:                       # evren hacme göre sıralı = öncelik
            c = candles_by_sym.get(sym)
            if not c:
                continue
            sig = generate_signal(c, self.cfg.strategy, self.cfg.risk)
            if sig:
                cands.append((sym, sig))
        if cands:
            log.info("Sinyaller: %s", ", ".join(f"{s.split('/')[0]}:{g.side}" for s, g in cands))
        for sym, sig in select_entries(cands, self.positions, self.cfg.portfolio):
            self._enter(sym, sig, candles_by_sym[sym], bal)

    def _enter(self, sym: str, sig, candles: list, bal: float):
        ref = candles[-1][4]
        stop_px = ref - sig.stop_dist if sig.side == "long" else ref + sig.stop_dist
        qty = position_size(bal, ref, stop_px, self.cfg.risk)
        if self.live:
            qty = self.broker.amount(sym, qty)
            if not self.broker.min_notional_ok(sym, qty, ref):
                log.info("%s: pozisyon borsa minimumunun altında, atlandı.", sym)
                return
        if qty <= 0:
            return
        try:
            fill = self.broker.market_open(sym, sig.side, qty) if self.live else \
                ref * ((1 + self.cfg.slippage) if sig.side == "long" else (1 - self.cfg.slippage))
        except Exception as e:
            log.error("%s giriş emri başarısız: %s", sym, e)
            return
        pos = open_position(sig.side, qty, fill, sig.stop_dist, self.cfg.risk,
                            candles[-1][0] + self._tf_ms(), sym)
        self.positions[sym] = pos
        if self.live:
            try:
                self.order_ids[sym] = self.broker.place_exits(sym, sig.side, qty, pos.stop, pos.take_profit)
            except Exception as e:
                # Stop konamadıysa pozisyonu korumasız bırakma: hemen kapat.
                log.error("%s stop/hedef konamadı (%s) -> pozisyon kapatılıyor.", sym, e)
                self.broker.close_market(sym, sig.side, qty)
                self.broker.cancel_all(sym)
                del self.positions[sym]
                return
        lev = self.cfg.risk.max_leverage
        margin = fill * qty / lev
        log.info("AÇILDI  %-14s %-5s qty=%g giriş=%g stop=%g (%.2f%%) hedef=%g | %dx teminat=%.2f USDT | "
                 "stopta %.2f USDT (ROE %.0f%%), hedefte +%.2f USDT (ROE +%.0f%%)",
                 sym, sig.side.upper(), qty, fill, pos.stop, sig.stop_dist / fill * 100, pos.take_profit,
                 lev, margin, qty * sig.stop_dist, -qty * sig.stop_dist / margin * 100,
                 qty * sig.stop_dist * self.cfg.risk.reward_risk,
                 qty * sig.stop_dist * self.cfg.risk.reward_risk / margin * 100)
        self._save()

    def step(self):
        self._refresh_universe()
        tf_ms = self._tf_ms()
        bar = (self.ex.milliseconds() // tf_ms) * tf_ms - tf_ms   # son kapanmış mumun açılış zamanı
        if bar <= self.last_bar:
            return
        limit = self.cfg.strategy.ema_trend + 150
        candles_by_sym: Dict[str, list] = {}
        for sym in dict.fromkeys(self.universe + list(self.positions)):
            try:
                c = fetch_closed_candles(self.ex, sym, self.cfg.strategy.timeframe, limit=limit)
                if c and c[-1][0] == bar:
                    candles_by_sym[sym] = c
            except Exception as e:
                log.warning("%s veri alınamadı: %s", sym, e)
        if not candles_by_sym:
            return                                   # borsa henüz yeni mumu yayınlamadı, sonra tekrar dene
        self.last_bar = bar
        self.manage(candles_by_sym)
        self.scan_and_enter(candles_by_sym)
        self._save()
        log.info("Tarama bitti | %d coin | açık pozisyon: %d %s | bakiye=%.2f", len(candles_by_sym),
                 len(self.positions), list(self.positions), self.balance())

    def run(self):
        log.info("Bot başladı | mod=%s profil=%s tf=%s kaldıraç=%dx bakiye=%.2f USDT | maks %d pozisyon, "
                 "işlem başı risk %%%.1f", self.cfg.mode, self.cfg.profile, self.cfg.strategy.timeframe,
                 self.cfg.risk.max_leverage, self.balance(),
                 self.cfg.portfolio.max_positions, self.cfg.risk.risk_per_trade * 100)
        while True:
            try:
                self.step()
            except KeyboardInterrupt:
                raise
            except Exception as e:
                log.exception("Döngü hatası: %s", e)
            time.sleep(self.cfg.poll_seconds)
