# Kripto Futures Trade Bot

Binance USDT-M Futures'taki **tüm likit coinleri** tarayan, uygun pozisyonlara kendisi girip çıkan,
risk yönetimi öncelikli bir bot. Çalıştıktan sonra onay beklemez.

> ⚠️ **Uyarı:** Kaldıraçlı vadeli işlemler yüksek risk içerir ve bu bot kâr garantisi vermez.
> Sırayla şunları yapın: **backtest → paper → testnet → küçük bakiyeyle canlı.**

## Strateji (4 saatlik mum)
| Koşul | LONG | SHORT |
|---|---|---|
| Ana trend | Fiyat > EMA200 | Fiyat < EMA200 |
| Tetik | EMA21, EMA55'i yukarı keser | EMA21, EMA55'i aşağı keser |
| Filtre | RSI < 70 | RSI > 30 |
| Volatilite | ATR ≥ fiyatın %0.2'si | aynı |

Sinyaller sadece kapanmış mumlarda üretilir, giriş bir sonraki mumda yapılır.

## İki profil
| | **swing** (varsayılan) | **gunluk** |
|---|---|---|
| Mum | 4 saat | 15 dakika |
| Tarama | 4 saatte bir | 15 dakikada bir |
| Stop | Fiyatın %10–15'i | Fiyatın %0.6–3'ü (2 × ATR) |
| Hedef | 2R (fiyatta %20–30) | 2R (fiyatta %1.2–6) |
| Kaldıraç | 3x | **20x** |
| Hedefte ROE (teminat üzerinden) | ~%60–90 | **~%24–120** |
| Stopta ROE | ~−%30–45 | ~−%12–60 |
| Hesap riski / işlem | %1 | **%1** (aynı) |
| Tutma süresi | Günler/haftalar | En fazla 24 saat |
| Kayıp molası | 4 kayıpta 24 saat | 4 kayıpta 6 saat |

> **ROE ≠ hesap getirisi.** Günlük profilde %1 stopla 1.000 USDT'lik hesapta pozisyon 1.000 USDT,
> teminat 50 USDT olur. Hedefte +20 USDT (ROE **+%40**, hesap +%2), stopta −10 USDT (ROE −%20, hesap −%1).
> Kaldıraç teminatı küçültür ama riski artırmaz; risk her zaman hesabın %1'idir.

Profil seçimi: `BOT_PROFILE=gunluk` (ortam değişkeni) veya `--profile gunluk`.
Her profil kendi durum (`state_<mod>_<profil>.json`) ve kayıt (`logs/bot_<mod>_<profil>.log`) dosyasını kullanır;
iki profil aynı anda ayrı pencerelerde çalışabilir.

Windows'ta çift tıklamalı dosyalar: `GUNLUK_TEST_ET.bat` (backtest), `GUNLUK_PAPER_BASLAT.bat` (sanal para).

## Coin seçimi ve portföy kuralları
| Kural | Değer | Neden |
|---|---|---|
| Taranan coinler | Tüm USDT-M perpetual'lar | |
| İşleme alınan | 24s hacmi ≥ 50M USDT olan **en hacimli 30 coin** (günde bir güncellenir) | Düşük hacimde kayma ve manipülasyon riski |
| Hariç | Stablecoin'ler (USDC, FDUSD, ...) | Hareket etmezler |
| Aynı anda en fazla | **5 pozisyon** → toplam açık risk ≤ %5 | |
| Aynı yönde en fazla | **3 pozisyon** | Altcoinler BTC ile birlikte hareket eder; 5 long = tek büyük bahis |
| Coin başına | 1 pozisyon | |
| Öncelik | Aynı anda çok sinyal varsa hacmi yüksek coin önce | |

Ayarlar `btcbot/config.py` → `PortfolioConfig`. Sadece belirli coinlerle çalışmak için `fixed_symbols` doldurun.

## Kâr / Zarar Dengesi (seçilen ayarlar)
| Kural | Değer | Neden |
|---|---|---|
| İşlem başına risk | Bakiyenin **%1**'i | Üst üste 10 kayıp ≈ %10 düşüş; hesap ayakta kalır |
| Stop | Fiyatın **%10-15**'i (3 × ATR(4s), en az %10) | BTC'de %10-15 düzeltmeler normal; stop gürültünün dışında |
| Aşırı oynaklık | Gerekli stop %15'i aşarsa işlem yok | |
| Hedef | **2R** → fiyatta %20-30 | %34 üzeri kazanma oranı yeterli |
| Başa-baş | 1R kârda stop girişe (+%0.15) çekilir | Kazanan işlem kayba dönmez |
| Kaldıraç | En fazla **3x**, izole marjin | Likidasyon stopun çok uzağında kalır |
| Günlük zarar limiti | **%3** | O gün yeni işlem açılmaz |
| Ardışık kayıp | **4 kayıpta 24 saat mola** | Kötü piyasa rejiminden korunma |

> **%1 fiyat hareketi değil, hesap riskidir.** Stop %12 uzaktaysa pozisyon küçülür:
> 1.000 USDT bakiye, %12 stop → pozisyon ≈ 83 USDT; stop olursa kayıp 10 USDT (%1).
> Geniş stop = küçük pozisyon = aynı risk.

Pozisyon büyüklüğü = `bakiye × %1 / stop mesafesi`. Stop likidasyon mesafesine çok yakınsa işlem açılmaz. Kaldıraç sadece teminatı belirler. Hesaplanan pozisyon değeri bakiye × 3'ü geçerse küçültülür.
Tüm ayarlar `btcbot/config.py` içinde.

## Kurulum
```bash
pip install -r requirements.txt
cp .env.example .env      # anahtarları ve BOT_MODE'u girin
```

## Kullanım
```bash
python main.py backtest --days 730 --top 30          # en hacimli 30 coin ile portföy testi
python main.py backtest --days 730 --symbols BTC,ETH,SOL --trades
python main.py backtest --days 730 --btc-only

BOT_MODE=paper   python main.py run         # gerçek fiyat, sanal para (API anahtarı gerekmez)
BOT_MODE=testnet python main.py run         # Binance Futures demo hesabı
BOT_MODE=live    python main.py run --yes   # GERÇEK PARA, onay sormadan (veya BOT_AUTO_CONFIRM=1)
```

- Bot her 4 saatlik mum kapanışında tüm coinleri tarar, pozisyonları yönetir, uygun olanlara kendisi girer.
- testnet/live: stop ve hedef borsada **reduce-only** emir olarak durur; bot kapansa bile pozisyonlar korunur.
  Stop emri konamazsa pozisyon hemen kapatılır (korumasız pozisyon bırakılmaz).
- Başa-başa çekerken önce yeni stop konur, sonra eski iptal edilir.
- Durum `state.json`'a yazılır; yeniden başlatmada açık pozisyonlar ve risk kilitleri unutulmaz.
- Bot 7/24 çalışmalı: bir VPS'te `tmux`/`systemd` ile çalıştırın. Bilgisayar kapanırsa yeni pozisyon açılmaz
  (açık pozisyonlar borsadaki stop/hedef emirleriyle korunmaya devam eder, ama başa-baş çekilemez).
- İşlemler günler/haftalar sürebilir; funding ücreti backtest'e dahil değildir.
- API anahtarında **çekim (withdraw) iznini kapalı** tutun, IP kısıtlaması koyun.
- Backtest bugünkü en hacimli coinleri kullanır; geçmişte batan coinler listede olmadığı için
  sonuçlar gerçeğinden biraz iyimser olabilir.

## Testler
```bash
python -m pytest -q
```

## Yapı
```
btcbot/config.py      ayarlar (risk + strateji)
btcbot/indicators.py  EMA, RSI, ATR
btcbot/strategy.py    sinyal üretimi
btcbot/risk.py        pozisyon büyüklüğü, günlük limit, mola
btcbot/scanner.py     coin evreni (likit perpetual'lar)
btcbot/portfolio.py   portföy limitleri (pozisyon/yön sınırı)
btcbot/position.py    stop / hedef / başa-baş yönetimi
btcbot/backtest.py    çoklu coin portföy backtest'i
btcbot/exchange.py    Binance bağlantısı (ccxt)
btcbot/bot.py         canlı döngü (çoklu coin, otonom)
main.py               komut satırı
```
