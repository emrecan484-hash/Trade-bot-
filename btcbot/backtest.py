"""Geçmiş veride strateji + risk kurallarının testi."""
import csv
from dataclasses import dataclass, field
from typing import List

from .config import Config
from .position import open_position, update_with_candle, pnl
from .risk import RiskGuard, position_size, utc
from .strategy import compute_indicators, signal_at


@dataclass
class Result:
    start_balance: float
    end_balance: float
    trades: List[dict] = field(default_factory=list)
    max_drawdown: float = 0.0

    def summary(self) -> str:
        n = len(self.trades)
        wins = [t for t in self.trades if t["pnl"] > 0]
        gp = sum(t["pnl"] for t in wins)
        gl = -sum(t["pnl"] for t in self.trades if t["pnl"] <= 0)
        pf = gp / gl if gl > 0 else float("inf")
        ret = (self.end_balance / self.start_balance - 1) * 100
        lines = [
            f"Başlangıç bakiyesi : {self.start_balance:,.2f} USDT",
            f"Bitiş bakiyesi     : {self.end_balance:,.2f} USDT  ({ret:+.2f}%)",
            f"İşlem sayısı       : {n}",
            f"Kazanma oranı      : {len(wins) / n * 100 if n else 0:.1f}%",
            f"Kâr faktörü        : {pf:.2f}",
            f"Maks. düşüş (DD)   : {self.max_drawdown * 100:.2f}%",
        ]
        return "\n".join(lines)


def run_backtest(candles: List[list], cfg: Config) -> Result:
    s, r = cfg.strategy, cfg.risk
    ind = compute_indicators(candles, s)
    balance = peak = cfg.paper_balance
    res = Result(balance, balance)
    guard = RiskGuard(r)
    pos = None
    cost = cfg.taker_fee

    for i in range(len(candles)):
        c = candles[i]
        if pos is not None and c[0] > pos.opened_at:
            out = update_with_candle(pos, c, r)
            if out:
                exit_px, reason = out
                exit_px *= (1 - cfg.slippage) if pos.side == "long" else (1 + cfg.slippage)
                p = pnl(pos, exit_px, cost)
                balance += p
                guard.on_trade_closed(utc(c[0]), p)
                res.trades.append({"opened": pos.opened_at, "closed": c[0], "side": pos.side,
                                   "entry": pos.entry, "exit": exit_px, "qty": pos.qty,
                                   "reason": reason, "pnl": p, "balance": balance})
                pos = None
        peak = max(peak, balance)
        res.max_drawdown = max(res.max_drawdown, (peak - balance) / peak)

        # Sinyal i. mumun kapanışında; giriş (i+1). mumun açılışında.
        if pos is None and i + 1 < len(candles):
            sig = signal_at(ind, i, s, r)
            if sig and guard.can_trade(utc(candles[i + 1][0]), balance):
                nxt = candles[i + 1]
                fill = nxt[1] * ((1 + cfg.slippage) if sig.side == "long" else (1 - cfg.slippage))
                stop_px = fill - sig.stop_dist if sig.side == "long" else fill + sig.stop_dist
                qty = position_size(balance, fill, stop_px, r)
                if qty > 0:
                    pos = open_position(sig.side, qty, fill, sig.stop_dist, r, nxt[0])
                    # giriş mumunun kendisini de yönet
                    out = update_with_candle(pos, nxt, r)
                    if out:
                        exit_px, reason = out
                        exit_px *= (1 - cfg.slippage) if pos.side == "long" else (1 + cfg.slippage)
                        p = pnl(pos, exit_px, cost)
                        balance += p
                        guard.on_trade_closed(utc(nxt[0]), p)
                        res.trades.append({"opened": pos.opened_at, "closed": nxt[0], "side": pos.side,
                                           "entry": pos.entry, "exit": exit_px, "qty": pos.qty,
                                           "reason": reason, "pnl": p, "balance": balance})
                        pos = None
    res.end_balance = balance
    return res


def load_csv(path: str) -> List[list]:
    """CSV: timestamp,open,high,low,close,volume (başlık satırı opsiyonel)."""
    rows = []
    with open(path) as f:
        for row in csv.reader(f):
            try:
                rows.append([int(float(row[0]))] + [float(x) for x in row[1:6]])
            except (ValueError, IndexError):
                continue
    return rows


def save_csv(path: str, candles: List[list]):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        w.writerows(candles)
