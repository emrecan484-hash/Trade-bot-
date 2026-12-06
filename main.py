"""Kullanım:
  python main.py backtest --days 365            # Binance'ten veri çekip test et
  python main.py backtest --csv data/btc_4h.csv # CSV ile test
  python main.py download --days 730 --out data/btc_4h.csv
  python main.py run                            # BOT_MODE=paper|testnet|live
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
    d = sub.add_parser("download")
    d.add_argument("--days", type=int, default=730)
    d.add_argument("--out", default="data/btc_4h.csv")
    sub.add_parser("run")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    cfg = Config()

    if args.cmd in ("backtest", "download"):
        from btcbot.backtest import run_backtest, load_csv, save_csv
        if getattr(args, "csv", None):
            candles = load_csv(args.csv)
        else:
            from btcbot.exchange import make_exchange, fetch_history
            cfg.mode = "paper"
            ex = make_exchange(cfg)
            since = ex.milliseconds() - args.days * 86_400_000
            print(f"{args.days} günlük {cfg.strategy.timeframe} veri indiriliyor...")
            candles = fetch_history(ex, cfg.symbol, cfg.strategy.timeframe, since)
        if args.cmd == "download":
            os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
            save_csv(args.out, candles)
            print(f"{len(candles)} mum kaydedildi -> {args.out}")
            return
        cfg.paper_balance = args.balance
        res = run_backtest(candles, cfg)
        if args.trades:
            from btcbot.risk import utc
            for t in res.trades:
                print(f"{utc(t['opened']):%Y-%m-%d %H:%M} {t['side']:5} {t['entry']:>10.1f} -> {t['exit']:>10.1f} "
                      f"{t['reason']:9} {t['pnl']:>+9.2f}  bakiye={t['balance']:.2f}")
        print(res.summary())
    elif args.cmd == "run":
        if cfg.mode == "live":
            ans = input("CANLI modda GERÇEK PARA ile işlem yapılacak. Devam için 'EVET' yazın: ")
            if ans.strip() != "EVET":
                print("İptal edildi.")
                return
        from btcbot.bot import Bot
        Bot(cfg).run()


if __name__ == "__main__":
    main()
