"""Kullanım:
  python main.py backtest --days 365 --top 30   # en hacimli 30 coin ile portföy testi
  python main.py backtest --days 365 --symbols BTC,ETH,SOL
  python main.py backtest --days 365 --btc-only
  python main.py backtest --csv data/btc_4h.csv # CSV ile test
  python main.py download --days 730 --out data/btc_4h.csv
  python main.py run                            # BOT_MODE=paper|testnet|live
  python main.py run --yes                      # canlıda onay sormadan başla (BOT_AUTO_CONFIRM=1 ile aynı)
"""
import argparse
import logging
import os
import sys

from btcbot.config import Config


def load_env(path=".env"):
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main():
    load_env()
    ap = argparse.ArgumentParser(description="BTC Futures işlem botu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backtest")
    b.add_argument("--csv")
    b.add_argument("--days", type=int, default=365)
    b.add_argument("--balance", type=float, default=1000.0)
    b.add_argument("--trades", action="store_true", help="tüm işlemleri listele")
    b.add_argument("--top", type=int, default=30, help="en hacimli N coin")
    b.add_argument("--symbols", help="virgülle ayrılmış coinler, örn. BTC,ETH,SOL")
    b.add_argument("--btc-only", action="store_true")
    b.add_argument("--profile", default=None, help="swing (4s) | gunluk (15dk, 20x)")
    d = sub.add_parser("download")
    d.add_argument("--days", type=int, default=730)
    d.add_argument("--out", default="data/btc_4h.csv")
    rp = sub.add_parser("run")
    rp.add_argument("--yes", action="store_true", help="canlı modda onay sorma")
    rp.add_argument("--profile", default=None, help="swing (4s) | gunluk (15dk, 20x)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    cfg = Config()
    if getattr(args, "profile", None):
        from btcbot.config import apply_profile
        cfg = apply_profile(Config(profile="swing"), args.profile)

    if args.cmd == "download":
        from btcbot.backtest import save_csv
        from btcbot.exchange import make_exchange, fetch_history
        cfg.mode = "paper"
        ex = make_exchange(cfg)
        candles = fetch_history(ex, cfg.symbol, cfg.strategy.timeframe, ex.milliseconds() - args.days * 86_400_000)
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        save_csv(args.out, candles)
        print(f"{len(candles)} mum kaydedildi -> {args.out}")
    elif args.cmd == "backtest":
        from btcbot.backtest import run_portfolio_backtest, load_csv
        cfg.paper_balance = args.balance
        if args.csv:
            data = {cfg.symbol: load_csv(args.csv)}
        else:
            from btcbot.exchange import make_exchange, fetch_history
            from btcbot.scanner import build_universe
            cfg.mode = "paper"
            ex = make_exchange(cfg)
            if args.btc_only:
                syms = [cfg.symbol]
            elif args.symbols:
                syms = [f"{x.strip().upper()}/USDT:USDT" for x in args.symbols.split(",")]
            else:
                cfg.portfolio.universe_size = args.top
                syms = build_universe(ex, cfg.portfolio)
            since = ex.milliseconds() - args.days * 86_400_000
            data = {}
            for sym in syms:
                print(f"{sym} {args.days} günlük {cfg.strategy.timeframe} veri indiriliyor...")
                data[sym] = fetch_history(ex, sym, cfg.strategy.timeframe, since)
        print(f"Profil: {cfg.profile} | {cfg.strategy.timeframe} | {cfg.risk.max_leverage}x kaldıraç")
        res = run_portfolio_backtest(data, cfg)
        if args.trades:
            from btcbot.risk import utc
            for t in res.trades:
                print(f"{utc(t['opened']):%Y-%m-%d %H:%M} {t['symbol'].split('/')[0]:<8} {t['side']:5} "
                      f"{t['entry']:>12g} -> {t['exit']:>12g} {t['reason']:9} {t['pnl']:>+9.2f} ROE={t.get('roe', 0):>+6.1f}%  bakiye={t['balance']:.2f}")
        print(res.summary())
        print("Not: geçmiş hacme göre değil BUGÜNKÜ hacme göre seçilen coinler kullanılır (hayatta kalma yanlılığı).")
    elif args.cmd == "run":
        if cfg.mode == "live" and not (args.yes or cfg.auto_confirm):
            ans = input("CANLI modda GERÇEK PARA ile işlem yapılacak. Devam için 'EVET' yazın: ")
            if ans.strip() != "EVET":
                print("İptal edildi.")
                return
        os.makedirs("logs", exist_ok=True)
        fh = logging.FileHandler(f"logs/bot_{cfg.mode}_{cfg.profile}.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(fh)
        from btcbot.bot import Bot
        Bot(cfg).run()


if __name__ == "__main__":
    main()
