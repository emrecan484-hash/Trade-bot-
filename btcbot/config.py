"""Tüm ayarlar burada. Risk parametreleri bilinçli olarak muhafazakâr seçildi.

Kâr/zarar dengesi (karar gerekçesi):
- İşlem başına risk: hesabın %1'i. 10 ardışık kayıp bile hesabı ~%10 eritir, batırmaz.
- Risk/Ödül: Stop = 1.5 x ATR, Hedef = 3 x ATR  -> 1:2. Böylece kazanma oranı
  %34'ün üzerinde olduğu sürece (komisyon hariç) sistem kârlıdır.
- 1R kâra ulaşınca stop başa-baş (giriş) seviyesine çekilir: kazanan işlem kaybedene dönmez.
- Maksimum kaldıraç 3x. Kaldıraç pozisyon büyüklüğünü değil, teminatı belirler;
  büyüklük her zaman risk hesabından gelir. Düşük kaldıraç likidasyonu stopun çok uzağında tutar.
- Günlük maksimum zarar %3, üst üste 3 kayıpta 24 saat mola (duygusal/rejim koruması).
- Aynı anda tek pozisyon.
"""
from dataclasses import dataclass, field
import os


@dataclass
class RiskConfig:
    risk_per_trade: float = 0.01        # hesabın %1'i
    stop_atr_mult: float = 1.5          # stop mesafesi = 1.5 * ATR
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
    timeframe: str = "1h"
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
