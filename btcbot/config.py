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
- Aynı anda tek pozisyon.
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
    max_consecutive_losses: int = 3
    cooldown_hours: int = 24
    max_position_notional_pct: float = 3.0  # pozisyon değeri <= 3 x bakiye (kaldıraçla uyumlu)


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
class Config:
    symbol: str = "BTC/USDT:USDT"
    mode: str = field(default_factory=lambda: os.getenv("BOT_MODE", "paper"))
    api_key: str = field(default_factory=lambda: os.getenv("BINANCE_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("BINANCE_API_SECRET", ""))
    taker_fee: float = 0.0005           # %0.05
    slippage: float = 0.0002            # %0.02
    paper_balance: float = 1000.0
    poll_seconds: int = 30
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
