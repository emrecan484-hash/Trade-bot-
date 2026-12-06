import math
import random

from btcbot.config import Config, RiskConfig
from btcbot.indicators import ema, rsi, atr
from btcbot.position import open_position, update_with_candle, pnl
from btcbot.risk import position_size, RiskGuard, utc
from btcbot.backtest import run_backtest
from btcbot.strategy import signal_at, Signal
from btcbot.backtest import run_portfolio_backtest
from btcbot.portfolio import select_entries
from btcbot.config import PortfolioConfig


def test_ema_constant():
    assert ema([5.0] * 30, 10)[-1] == 5.0


def test_rsi_bounds():
    xs = [100 + math.sin(i / 3) * 5 for i in range(100)]
    assert all(0 <= v <= 100 for v in rsi(xs) if v is not None)
    assert rsi(list(range(1, 50)))[-1] == 100.0


def test_atr_positive():
    h = [i + 2 for i in range(50)]; l = [i for i in range(50)]; c = [i + 1 for i in range(50)]
    assert atr(h, l, c)[-1] > 0


def test_position_size_risks_one_percent():
    r = RiskConfig()
    qty = position_size(10_000, 50_000, 49_500, r)   # 500$ stop mesafesi
    assert abs(qty * 500 - 100) < 1e-9                # 10k * %1 = 100$


def test_position_size_capped_by_leverage():
    r = RiskConfig()
    qty = position_size(1_000, 50_000, 49_990, r)     # çok dar stop -> büyük pozisyon
    assert qty * 50_000 <= 1_000 * r.max_leverage + 1e-6


def test_long_stop_target_breakeven():
    r = RiskConfig()
    p = open_position("long", 1, 100, 10, r, 0)
    assert (p.stop, p.take_profit) == (90, 120)
    assert update_with_candle(p, [1, 100, 111, 99, 110, 0], r) is None and p.breakeven_done
    px, why = update_with_candle(p, [2, 105, 106, 99, 100, 0], r)
    assert why == "breakeven" and px >= 100


def test_same_candle_both_hit_counts_as_stop():
    r = RiskConfig()
    p = open_position("short", 1, 100, 10, r, 0)
    px, why = update_with_candle(p, [1, 100, 115, 75, 90, 0], r)
    assert why == "stop" and px == 110


def test_pnl_fees():
    r = RiskConfig()
    p = open_position("long", 2, 100, 10, r, 0)
    assert abs(pnl(p, 110, 0.001) - (20 - (100 + 110) * 2 * 0.001)) < 1e-9


def test_guard_daily_loss_and_streak():
    g = RiskGuard(RiskConfig())
    t = utc(1_700_000_000_000)
    assert g.can_trade(t, 1000)
    assert not g.can_trade(t, 969)                    # %3.1 günlük zarar
    g2 = RiskGuard(RiskConfig())
    for _ in range(RiskConfig().max_consecutive_losses):
        g2.on_trade_closed(t, -1)
    assert not g2.can_trade(t, 1000)


def test_backtest_runs_and_respects_risk():
    random.seed(7)
    candles, px, ts = [], 30_000.0, 1_600_000_000_000
    for i in range(8000):
        drift = 0.0006 if (i // 500) % 2 == 0 else -0.0006
        o = px
        px = max(1000, px * (1 + drift + random.gauss(0, 0.006)))
        hi, lo = max(o, px) * (1 + abs(random.gauss(0, 0.002))), min(o, px) * (1 - abs(random.gauss(0, 0.002)))
        candles.append([ts + i * 3_600_000, o, hi, lo, px, 1.0])
    cfg = Config(); cfg.paper_balance = 1000
    res = run_backtest(candles, cfg)
    assert len(res.trades) > 5
    for t in res.trades:   # hiçbir işlem bakiyenin ~%1.5'inden fazla kaybettirmemeli (kayma+komisyon payı)
        prev = t["balance"] - t["pnl"]
        assert t["pnl"] > -prev * 0.015
    print(res.summary())


def test_stop_is_between_10_and_15_percent():
    cfg = Config()
    n = 5
    ind = {"close": [100.0] * n, "fast": [1, 1, 1, 1, 3], "slow": [2, 2, 2, 2, 2],
           "trend": [50] * n, "rsi": [50] * n, "atr": [1.0] * n}          # düşük ATR
    sig = signal_at(ind, 4, cfg.strategy, cfg.risk)
    assert sig.side == "long" and abs(sig.stop_dist - 10.0) < 1e-9      # taban %10
    ind["atr"] = [4.0] * n                                              # 3*4 = %12
    assert abs(signal_at(ind, 4, cfg.strategy, cfg.risk).stop_dist - 12.0) < 1e-9
    ind["atr"] = [6.0] * n                                              # 3*6 = %18 > %15
    assert signal_at(ind, 4, cfg.strategy, cfg.risk) is None


def test_wide_stop_still_risks_one_percent():
    r = RiskConfig()
    qty = position_size(1_000, 100_000, 88_000, r)    # %12 stop
    assert abs(qty * 12_000 - 10) < 1e-9               # kayıp = 10 USDT = %1
    assert qty * 100_000 < 100                         # pozisyon değeri ~83 USDT


def test_stop_beyond_liquidation_rejected():
    assert position_size(1_000, 100_000, 70_000, RiskConfig()) == 0.0   # %30 stop, 3x'te likidasyona çok yakın


def _synthetic(seed, n=8000, start=30_000.0, vol=0.006):
    random.seed(seed)
    out, px, ts = [], start, 1_600_000_000_000
    for i in range(n):
        drift = 0.0006 if (i // 500) % 2 == 0 else -0.0006
        o = px
        px = max(0.01, px * (1 + drift + random.gauss(0, vol)))
        hi, lo = max(o, px) * (1 + abs(random.gauss(0, 0.002))), min(o, px) * (1 - abs(random.gauss(0, 0.002)))
        out.append([ts + i * 3_600_000, o, hi, lo, px, 1.0])
    return out


def test_select_entries_limits():
    class P:  # açık pozisyon taklidi
        def __init__(self, side): self.side = side
    p = PortfolioConfig()
    sig_l, sig_s = Signal("long", 1, 0.1, 0.01), Signal("short", 1, 0.1, 0.01)
    cands = [(f"C{i}", sig_l) for i in range(6)] + [("S1", sig_s), ("S2", sig_s)]
    chosen = select_entries(cands, {}, p)
    assert len(chosen) == p.max_positions
    assert sum(1 for _, s in chosen if s.side == "long") == p.max_same_direction
    chosen = select_entries([("C0", sig_l), ("C9", sig_l)], {"C0": P("long")}, p)
    assert [c[0] for c in chosen] == ["C9"]           # aynı coin'e ikinci pozisyon yok


def test_portfolio_backtest_respects_limits():
    data = {f"COIN{k}/USDT:USDT": _synthetic(k, start=10.0 * (k + 1), vol=0.006 + k * 0.001) for k in range(8)}
    cfg = Config(); cfg.paper_balance = 1000
    res = run_portfolio_backtest(data, cfg)
    assert len({t["symbol"] for t in res.trades}) > 1
    # aynı anda açık pozisyon sayısı limiti aşmamalı
    events = sorted([(t["opened"], 1) for t in res.trades] + [(t["closed"], -1) for t in res.trades],
                    key=lambda e: (e[0], e[1]))
    open_n = peak = 0
    for _, d in events:
        open_n += d; peak = max(peak, open_n)
    assert peak <= cfg.portfolio.max_positions
    for t in res.trades:
        assert t["pnl"] > -(t["balance"] - t["pnl"]) * 0.015


def test_non_crypto_excluded():
    from btcbot.scanner import is_crypto
    p = PortfolioConfig()
    assert is_crypto({"base": "BTC", "info": {"underlyingType": "COIN"}}, p)
    assert is_crypto({"base": "SOL", "info": {}}, p)
    assert not is_crypto({"base": "NVDA", "info": {}}, p)
    assert not is_crypto({"base": "NEWSTOCK", "info": {"underlyingType": "EQUITY"}}, p)
    assert not is_crypto({"base": "GOLDX", "info": {"underlyingType": "COIN", "underlyingSubType": ["Commodity"]}}, p)


def test_summary_has_quarters():
    data = {"A/USDT:USDT": _synthetic(1)}
    cfg = Config(); cfg.paper_balance = 1000
    assert "Çeyrek bazında PnL" in run_portfolio_backtest(data, cfg).summary()


def _gunluk():
    from btcbot.config import apply_profile
    return apply_profile(Config(profile="swing"), "gunluk")


def test_gunluk_profile_risk_and_roe():
    from btcbot.position import roe
    cfg = _gunluk()
    r = cfg.risk
    assert cfg.strategy.timeframe == "15m" and r.max_leverage == 20
    # 1.000 USDT, %1 stop -> pozisyon 1.000 USDT, stopta -10 USDT (%1), hedefte +20 USDT
    qty = position_size(1000, 100.0, 99.0, r)
    assert abs(qty * 1.0 - 10) < 1e-9
    p = open_position("long", qty, 100.0, 1.0, r, 0)
    assert abs(roe(p, 20.0, r.max_leverage) - 40.0) < 1e-6        # hedefte ROE +%40
    assert abs(roe(p, -10.0, r.max_leverage) + 20.0) < 1e-6       # stopta ROE -%20
    # en geniş stop (%3) likidasyondan (~%5) önce gelir -> pozisyon açılabilir
    assert position_size(1000, 100.0, 97.0, r) > 0
    # %4.5 stop likidasyona çok yakın -> reddedilir
    assert position_size(1000, 100.0, 95.5, r) == 0.0


def test_gunluk_max_hold_closes_position():
    from btcbot.position import expired
    r = _gunluk().risk
    p = open_position("long", 1, 100, 1, r, 0)
    tf = 15 * 60_000
    assert not expired(p, 23 * 3_600_000, tf, r)
    assert expired(p, 24 * 3_600_000 - tf, tf, r)


def test_gunluk_portfolio_backtest_respects_one_percent():
    cfg = _gunluk(); cfg.paper_balance = 1000
    data = {}
    for k in range(5):
        random.seed(100 + k)
        out, px, ts = [], 10.0 * (k + 1), (1_600_000_000_000 // 900_000) * 900_000
        for i in range(6000):
            drift = 0.0004 if (i // 300) % 2 == 0 else -0.0004
            o = px; px *= 1 + drift + random.gauss(0, 0.0025)
            out.append([ts + i * 900_000, o, max(o, px) * 1.001, min(o, px) * 0.999, px, 1.0])
        data[f"D{k}/USDT:USDT"] = out
    res = run_portfolio_backtest(data, cfg)
    assert len(res.trades) > 20
    for t in res.trades:
        assert t["pnl"] > -(t["balance"] - t["pnl"]) * 0.013     # %1 + komisyon/kayma payı
        assert (t["closed"] - t["opened"]) <= 24 * 3_600_000
    print(res.summary())
