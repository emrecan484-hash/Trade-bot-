"""Tüm ayarlar burada. Risk parametreleri bilinçli olarak muhafazakâr seçildi.

Kâr/zarar dengesi (karar gerekçesi):
- İşlem başına risk: hesabın %1'i (fiyat hareketi değil, STOP OLUNCA kaybedilen hesap payı).
  10 ardışık kayıp bile hesabı ~%10 eritir, batırmaz.
- Stop mesafesi FİYATIN %10-15'i: BTC'de %10-15'lik düzeltmeler normal olduğundan stop bu
  gürültünün dışında durur (4 saatlik ATR x 3, en az %10, en fazla %15).
  Stop geniş olduğu için pozisyon küçülür: %12 stop ile pozisyon değeri ~ bakiyenin %8'i.
- Risk/Ödül 1:2 -> hedef fiyatta %20-30. Kazanma oranı %34'ün üzerindeyse sistem kârlıdır.
- 1R kâra ulaşınca stop başa-baş (giriş) seviyesine çekilir: kazanan işlem kaybedene dönmez.
- Maksimum kaldıraç 3x (izole). 3x'te likidasyon ~%33 uzakta, %15'lik en geniş stopun çok ötesinde.
  Kaldıraç sadece teminatı belirler; büyüklük her zaman risk hesabından gelir.
- Günlük maksimum zarar %3, üst üste 3 kayıpta 24 saat mola (duygusal/rejim koruması).

Çoklu coin (portföy) kuralları:
- Tüm USDT-M perpetual coinler taranır; sadece likit olanlar (24s hacim >= 50M USDT,
  en hacimli 30 coin, stablecoin'ler hariç) işleme alınır. Düşük hacimli coinlerde kayma
  ve manipülasyon riski yüksek.
- Aynı anda en fazla 5 pozisyon -> toplam açık risk en fazla %5.
- Aynı yönde en fazla 3 pozisyon: altcoinler BTC ile yüksek korelasyonlu, 5 long aslında
  tek büyük bahistir.
- Coin başına tek pozisyon. Günlük %3 zarar limiti ve mola tüm portföy için geçerli.
"""
from dataclasses import dataclass, field
import os


@dataclass
class RiskConfig:
    risk_per_trade: float = 0.01        # hesabın %1'i
    stop_atr_mult: float = 3.0          # stop mesafesi = 3 * ATR(4s)
    min_stop_pct: float = 0.10          # stop fiyatın en az %10 uzağında
    max_stop_pct: float = 0.15          # en fazla %15 (daha genişse işlem yok)
    reward_risk: float = 2.0            # hedef = 2R
    breakeven_at_r: float = 1.0         # 1R kârda stop girişe çekilir
    breakeven_buffer: float = 0.0015    # komisyon+kaymayı karşılayan %0.15 tampon
    max_leverage: int = 3
    max_daily_loss: float = 0.03        # günlük %3 zarar limiti
    max_consecutive_losses: int = 4     # portföyde daha çok işlem olduğu için 4
    cooldown_hours: int = 24
    max_position_notional_pct: float = 3.0  # pozisyon değeri <= 3 x bakiye (kaldıraçla uyumlu)
    max_hold_hours: float = 0           # 0 = süre sınırı yok; günlük profilde 24 saat


@dataclass
class StrategyConfig:
    timeframe: str = "4h"
    ema_fast: int = 21
    ema_slow: int = 55
    ema_trend: int = 200
    rsi_period: int = 14
    rsi_long_max: float = 70.0          # aşırı alımda long açma
    rsi_short_min: float = 30.0         # aşırı satımda short açma
    atr_period: int = 14
    min_atr_pct: float = 0.002          # çok durgun piyasada işlem yok (ATR < %0.2)


@dataclass
class PortfolioConfig:
    max_positions: int = 5
    max_same_direction: int = 3
    universe_size: int = 30             # en hacimli N coin
    min_quote_volume: float = 50_000_000  # 24s hacim alt sınırı (USDT)
    universe_refresh_hours: int = 24
    exclude: tuple = ("USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USDE", "EUR")
    # Binance'teki hisse / emtia / fon vadelileri (coin değil). Borsa bilgisinden de otomatik
    # elenir; bu liste yedek güvencedir.
    non_crypto: tuple = ("NVDA", "MSTR", "MU", "SNDK", "SKHYNIX", "XAU", "XAG", "SOXL", "SOXS", "KORU",
                         "TSLA", "AAPL", "AMZN", "GOOGL", "META", "MSFT", "COIN", "HOOD", "CRCL",
                         "PLTR", "AMD", "INTC", "TQQQ", "SQQQ", "SPY", "QQQ", "XPT", "XPD")
    fixed_symbols: tuple = ()           # boş değilse sadece bu coinler işlenir


@dataclass
class Config:
    symbol: str = "BTC/USDT:USDT"       # tek coin backtest'inde varsayılan
    mode: str = field(default_factory=lambda: os.getenv("BOT_MODE", "paper"))
    api_key: str = field(default_factory=lambda: os.getenv("BINANCE_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("BINANCE_API_SECRET", ""))
    taker_fee: float = 0.0005           # %0.05
    slippage: float = 0.0002            # %0.02
    paper_balance: float = 1000.0
    poll_seconds: int = 60
    auto_confirm: bool = field(default_factory=lambda: os.getenv("BOT_AUTO_CONFIRM", "0") == "1")
    profile: str = field(default_factory=lambda: os.getenv("BOT_PROFILE", "swing"))
    portfolio: PortfolioConfig = field(default_factory=PortfolioConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)

    def __post_init__(self):
        apply_profile(self, self.profile)


PROFILES = ("swing", "gunluk")


def apply_profile(cfg: "Config", name: str) -> "Config":
    """swing : 4 saatlik mum, %10-15 stop, 3x kaldıraç, işlemler günler/haftalar sürer.
    gunluk: 15 dakikalık mum, %0.6-3 stop, 20x kaldıraç, en fazla 24 saat tutulur.

    Günlük profilde kâr/zarar dengesi:
    - Hesap riski yine işlem başına %1. Kaldıraç sadece teminatı küçültür.
    - Hedef 2R: fiyatta %1.2-6 -> 20x'te teminat üzerinden (ROE) %24-120 kâr.
    - Stop olursa ROE -%12-60 ama hesaptan giden sadece %1.
    - Örnek: 1.000 USDT, %1 stop -> pozisyon 1.000 USDT, teminat 50 USDT (20x).
      Hedef: +20 USDT (ROE +%40), stop: -10 USDT (ROE -%20, hesabın %1'i).
    - 20x'te likidasyon ~%5 uzakta; en geniş stop %3 olduğu için stop her zaman önce gelir.
    - 4 kayıpta 6 saat mola, günlük %3 zarar limiti.
    """
    name = (name or "swing").lower()
    if name not in PROFILES:
        raise SystemExit(f"Bilinmeyen profil: {name}. Seçenekler: {', '.join(PROFILES)}")
    cfg.profile = name
    if name == "gunluk":
        s, r, p = cfg.strategy, cfg.risk, cfg.portfolio
        s.timeframe, s.ema_fast, s.ema_slow, s.ema_trend = "15m", 9, 21, 200
        s.min_atr_pct = 0.001
        r.stop_atr_mult, r.min_stop_pct, r.max_stop_pct = 2.0, 0.006, 0.03
        r.reward_risk, r.breakeven_at_r = 2.0, 1.0
        r.max_leverage = 20
        r.cooldown_hours = 6
        r.max_hold_hours = 24
        p.universe_refresh_hours = 4
    return cfg


def timeframe_ms(tf: str) -> int:
    unit = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}[tf[-1]]
    return int(tf[:-1]) * unit
