"""Geçmiş veride strateji + risk kurallarının testi."""
import csv
from dataclasses import dataclass, field
from typing import Dict, List

from .config import Config
from .portfolio import select_entries
from .config import timeframe_ms
from .position import Position, open_position, update_with_candle, pnl, roe, expired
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
        wr = [t["roe"] for t in self.trades if t["pnl"] > 0 and "roe" in t]
        lr = [t["roe"] for t in self.trades if t["pnl"] <= 0 and "roe" in t]
        if wr or lr:
            lines.append(f"Ort. ROE (teminat) : kazanan {sum(wr) / len(wr) if wr else 0:+.1f}%  |  "
                         f"kaybeden {sum(lr) / len(lr) if lr else 0:+.1f}%")
        if self.trades:
            days = max(1, (self.trades[-1]["closed"] - self.trades[0]["opened"]) / 86_400_000)
            lines.append(f"Günlük ort. işlem  : {n / days:.1f}")
        reasons = {}
        for t in self.trades:
            reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
        if reasons:
            lines.append("Çıkış sebepleri    : " + ", ".join(f"{k}={v}" for k, v in sorted(reasons.items())))
        by_q = {}
        for t in self.trades:
            d = utc(t["closed"])
            by_q.setdefault(f"{d.year} Ç{(d.month - 1) // 3 + 1}", []).append(t["pnl"])
        if by_q:
            lines.append("Çeyrek bazında PnL :")
            for q, ps in sorted(by_q.items()):
                lines.append(f"  {q:<10} {len(ps):>3} işlem  {sum(ps):>+10.2f} USDT")
        by_sym = {}
        for t in self.trades:
            by_sym.setdefault(t.get("symbol", "?"), []).append(t["pnl"])
        if len(by_sym) > 1:
            lines.append("Coin bazında PnL   :")
            for sym, ps in sorted(by_sym.items(), key=lambda kv: -sum(kv[1])):
                lines.append(f"  {sym.split('/')[0]:<10} {len(ps):>3} işlem  {sum(ps):>+10.2f} USDT")
        return "\n".join(lines)


def run_portfolio_backtest(data: Dict[str, List[list]], cfg: Config) -> Result:
    """Çoklu coin backtest. Sinyal mum kapanışında, giriş bir sonraki mumun açılışında.
    Sözlük sırası öncelik sırasıdır (likiditesi yüksek coin önce)."""
    s, r = cfg.strategy, cfg.risk
    ind = {sym: compute_indicators(c, s) for sym, c in data.items()}
    idx = {sym: {c[0]: i for i, c in enumerate(cs)} for sym, cs in data.items()}
    timeline = sorted({c[0] for cs in data.values() for c in cs})
    tf_ms = timeframe_ms(s.timeframe)
    balance = peak = cfg.paper_balance
    res = Result(balance, balance)
    guard = RiskGuard(r)
    positions: Dict[str, Position] = {}
    pending: List[tuple] = []

    def close(sym, ts, exit_px, reason):
        nonlocal balance
        pos = positions.pop(sym)
        exit_px *= (1 - cfg.slippage) if pos.side == "long" else (1 + cfg.slippage)
        p = pnl(pos, exit_px, cfg.taker_fee)
        balance += p
        guard.on_trade_closed(utc(ts), p)
        res.trades.append({"symbol": sym, "opened": pos.opened_at, "closed": ts, "side": pos.side,
                           "entry": pos.entry, "exit": exit_px, "qty": pos.qty,
                           "reason": reason, "pnl": p, "balance": balance,
                           "roe": roe(pos, p, r.max_leverage)})

    for ts in timeline:
        # 1) Önceki mumda seçilen girişleri bu mumun açılışında aç
        if pending and guard.can_trade(utc(ts), balance):
            for sym, sig in pending:
                i = idx[sym].get(ts)
                if i is None or sym in positions:
                    continue
                o = data[sym][i][1]
                fill = o * ((1 + cfg.slippage) if sig.side == "long" else (1 - cfg.slippage))
                stop_px = fill - sig.stop_dist if sig.side == "long" else fill + sig.stop_dist
                qty = position_size(balance, fill, stop_px, r)
                if qty > 0:
                    positions[sym] = open_position(sig.side, qty, fill, sig.stop_dist, r, ts, sym)
        pending = []
        # 2) Açık pozisyonları bu mumla yönet
        for sym in list(positions):
            i = idx[sym].get(ts)
            if i is None:
                continue
            out = update_with_candle(positions[sym], data[sym][i], r)
            if out:
                close(sym, ts, *out)
            elif expired(positions[sym], ts, tf_ms, r):      # günlük profilde süre doldu
                close(sym, ts, data[sym][i][4], "süre")
        peak = max(peak, balance)
        res.max_drawdown = max(res.max_drawdown, (peak - balance) / peak)
        # 3) Mum kapanışında sinyalleri topla
        cands = []
        for sym in data:
            i = idx[sym].get(ts)
            if i is None or i + 1 >= len(data[sym]):
                continue
            sig = signal_at(ind[sym], i, s, r)
            if sig:
                cands.append((sym, sig))
        pending = select_entries(cands, positions, cfg.portfolio)
    res.end_balance = balance
    return res


def run_backtest(candles: List[list], cfg: Config) -> Result:
    return run_portfolio_backtest({cfg.symbol: candles}, cfg)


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
