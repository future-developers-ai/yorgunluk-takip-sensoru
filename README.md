# Operatör Yorgunluk ve Dikkat Analizi — Teknik Prototip

Webcam görüntüsünden operatörün yorgunluk ve dikkat durumunu gerçek zamanlı analiz eden kural tabanlı bilgisayarlı görü sistemi. Sistem operatörü dört durumdan birine ayırır: `uyanik`, `hafif_uykulu`, `yorgun`, `belirsiz`.

MediaPipe Face Landmarker her kare için 478 yüz noktası, 52 blendshape skoru ve başın 4×4 dönüş matrisini verir. Ekip bu çıktılardan göz, ağız/esneme, baş duruşu ve görünürlük ölçümleri hesaplar ve **kural tabanlı** karar verir. Sistem model eğitmez.

> Görev takibi ClickUp'ta yürütülür. Görevlerin güncel ve tek doğru metni ClickUp'tadır.
> Ortak sözleşme, göz/ağız/baş/görünürlük ölçümleri, işaretler, karar/histerezis, canlı sistem, uyarı/JSON ve toplu ölçüm `main` içindedir.

---

## Mevcut durum (4 Aralık 2026)

- [G1 sözleşme ve veri hazırlığı](docs/goz/G1.md), [G2 göz ölçümü](docs/goz-olcumu.md),
  [G3 göz işaretleri](docs/goz/G3.md) ve [G4 karar/histerezis](docs/goz/G4.md) belgelenmiştir.
- Teknik not bölümleri: [göz](docs/teknik-not/goz.md), [ağız ve uyarı](docs/teknik-not/agiz.md),
  [baş ve canlı sistem](docs/teknik-not/bas.md), [görünürlük ve belirsiz](docs/teknik-not/gorunurluk.md).
- Veri notları: [Fold1](docs/veri/Fold1.md), [Fold2](docs/veri/Fold2.md),
  [Fold3](docs/veri/Fold3.md), [Fold4](docs/veri/Fold4.md).
- [G5 göz seçimi](docs/goz/G5.md) dokuz Fold1–Fold2 denemesiyle yapıldı ve seçilen
  1,0 s / 0,15 eşikleri Fold3'te kontrol edildi. Yakalama ayarda %62,5, kontrolde
  %41,67; %80 hedefi karşılanmadı. Yanlış alarm her iki grupta ≤1/10 dk.
- [G6 final testi](docs/goz/G6.md), `v0.1` ile dondurulan `main` üzerinde Fold4'te
  tek kez tamamlandı: 36 video, 0 atlanan. Yanlış alarm 0,1788/10 dk (hedefe
  ulaşıldı); yakalama ve kişi içi ayrım %66,67 (iki %80 hedefine ulaşılamadı).
  Finalden sonra hiçbir eşik değiştirilmedi.

---

## Gereksinimler

- **Python:** 3.12 *(en az 3.10; GitHub CI Python 3.12 kullanır)*
- **Donanım:** Standart bir webcam *(canlı kullanım için; birim testler kamera gerektirmez)*
- **ffmpeg:** İsteğe bağlı *(yalnızca OpenCV'nin doğrudan açamadığı video dosyalarını `.parquet` çıkarımında dönüştürmek için gerekir; PATH üzerinde olmalıdır)*

---

## Kurulum (Adım Adım)

### 1. Repoyu klonlayın

```bash
git clone https://github.com/future-developers-ai/yorgunluk-takip-sensoru.git
cd yorgunluk-takip-sensoru
```

### 2. Sanal ortam oluşturun ve etkinleştirin

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Paketleri kurun

```bash
python -m pip install -e ".[dev]"
```

> Linux ortamlarında MediaPipe için `libegl1` ve `libgles2` sistem paketleri gerekebilir: `sudo apt-get install -y libegl1 libgles2`.

### 4. MediaPipe yüz modelini indirin

```bash
python scripts/get_model.py
```

Bu komut `models/face_landmarker.task` dosyasını otomatik olarak indirir *(model dosyası `.gitignore` kapsamındadır, repoya girmez)*.

---

## Çalıştırma Örnekleri

### Canlı Webcam ile Çalıştırma

Oturumun ilk 30 saniyesinde operatörün normal duruşu ve göz açıklığı kalibre edilir; ardından ekranda durum/uyarı gösterilir ve istenirse panel JSON akışı dosyaya yazılır:

```bash
python -m app.main --source 0
```

**Nabız sesi.** Durum `yorgun` olunca ya da baş eğimi kuralı sağlanınca ses, son tetiklemeden sonra
5 sn boyunca nabız gibi tekrarlar (400 ms bip, 300 ms sessizlik). Baş eğimi kuralı, kalibre nötr
duruşa göre başın öne ≥ 10° ya da sağa/sola yana ≥ 8° eğilip 1 sn kesintisiz kalmasıdır; göz
kapanması aranmaz. Bu sırada pencerede kırmızı çerçeve ve "SES" yazısı görünür. Eşikler
`config.toml` içindeki `[ses]` bölümündedir; `--ekransiz` ile ses kapalıdır.

Bir video dosyasını ekransız işleyip JSON Lines panel çıktısı üretmek için:

```bash
python -m app.main --source ornek_video.mp4 --cikti data/panel.jsonl --ekransiz
```

### Videolardan `.parquet` Çıkarımı

UTA-RLDD videolarını kare kare sayı tablosuna (`.parquet`) dönüştürmek için:

```bash
python scripts/extract.py data/uta/Fold2 --cikti data/parquet/Fold2
```

### Toplu Ölçüm ve Başarı Hedefleri Tablosu

Ortak `.parquet` dosyaları üzerinde tüm kural hattını çalıştırıp başarı ölçütlerini hesaplamak için:

```bash
# Ayar bölmesi (Fold1 + Fold2, katılımcı 1–24)
python scripts/run_rules.py --split ayar --parquet data/parquet

# Kontrol bölmesi (Fold3, katılımcı 25–36 — yazılı onay ister)
python scripts/run_rules.py --split kontrol --parquet data/parquet

# Final test bölmesi (Fold4, katılımcı 37–48 — yazılı onay ister, tek seferlik)
python scripts/run_rules.py --split test --parquet data/parquet
```

### Testler ve Kod Kontrolü

```bash
python -m pytest -q
ruff check . --select E4,E7,E9,F
```

---

## Karar Mantığı ve Uyarılar

Özellik modülleri yorgunluk hakkında karar vermez. Kurallar işaret (`Isaret`) veya görünürlük oyu (`Vote`) üretir:

| İşaret / Oy | Güç / Tür | Tanım |
|---|---|---|
| `uzun_kapanma` | Güçlü | Göz eşik süreden uzun kesintisiz kapalı kalır |
| `perclos_yuksek` | Zayıf | Son pencerede PERCLOS eşik değeri aşar |
| `sik_esneme` | Zayıf | Yapılandırılan zaman penceresindeki esneme sayısı eşiğe ulaşır |
| `bas_dusmesi` | Güçlü | Baş hızla öne eğilir ve aynı anda gözler kapanır |
| `belirsiz` | Oy (`Vote`) | Yüz görünmüyor, görüntü karanlık ya da baş aşırı dönük |

`yorgun` kararı yalnızca birleştirme modülünde verilir: son pencerede en az bir güçlü işaret ya da en az iki farklı zayıf işaret gerekir.

**Karar sırası:**
1. Yorgunluk kuralı sağlanıyorsa durum `yorgun` olur *(ekranda yazı + nabız gibi tekrarlayan ses)*.
2. Yüz kaybolmuşsa ve kaybolmadan hemen önce bir yorgunluk işareti ya da baş düşmesi görülmüşse durum `yorgun` olarak kalır.
3. Yüz görünmüyorsa, görüntü karanlıksa ya da baş aşırı dönükse durum `belirsiz` olur *(uyarı yok)*.
4. En az bir zayıf işaret varsa durum `hafif_uykulu` olur *(ekranda yazı)*.
5. Hiçbiri sağlanmıyorsa durum `uyanik` olur *(uyarı yok)*.

Tüm eşik, süre ve pencere değerleri `config.toml` dosyasından okunur. Panel JSON Lines biçimi [docs/panel-arayuzu.md](docs/panel-arayuzu.md) dosyasında belgelenmiştir.

---

## Veri ve Başarı Hedefleri

Veri seti [UTA-RLDD](https://sites.google.com/view/utarldd/home)'dir. Etiketler video başınadır: `0` (uyanık), `5` (hafif uykulu), `10` (uykulu).

| Fold | Kullanım |
|---|---|
| Fold1, Fold2 | Eşik ayarı |
| Fold3 | Doğrulama (kontrol) |
| Fold4 | Final test |
| Fold5 | Yedek (indirilmez) |

**Video, yüz görüntüsü, `.parquet` dosyaları ve kişi adı repoya girmez. Repo herkese açıktır.**

| Ölçüt | Hedef |
|---|---|
| Uyanık (`0`) videolarında 10 dakikadaki `yorgun` uyarısı | En fazla 1 |
| En az bir `yorgun` uyarısı çıkan uykulu (`10`) video oranı | En az %80 |
| Uykulu videosunda uyanık videosundan uzun `yorgun` süresi olan kişi oranı | En az %80 |
| Canlı webcam işlem hızı | En az 15 kare/sn |
| Uyarı gecikmesi (webcam demosu) | En fazla 2 saniye |

---

## Proje Yapısı

```text
contracts.py          ortak veri tipleri (Frame, FaceObs, Features, Isaret, Vote, Decision)
config.toml           tüm modüllerin eşik ve süre ayarları
yorgunluk/            config.toml okuyucu ve doğrulayıcı
capture/              kare kaynağı (webcam/video) ve MediaPipe Face Landmarker sarmalayıcısı
features/             göz, ağız, baş açısı ve görünürlük ölçüm modülleri
rules/                işaret kuralları, belirsiz oyu ve histerezisli karar modülü
app/                  canlı döngü, hız ölçümü, iki seviyeli uyarı ve JSON Lines panel çıktısı
scripts/              model indirme, video→parquet çıkarımı, toplu çalıştırıcı ve bölme denetimi
eval/                 başarı hedefleri ve toplu ölçüm modülleri
tests/                birim testleri, entegrasyon testleri ve 6 sahte senaryo (tests/fixtures/)
labels/               Fold1–Fold4 etiket ve dönüş CSV dosyaları
docs/                 sözleşme, panel arayüzü, veri notları ve teknik notlar
data/                 yerel videolar ve .parquet dosyaları (repoya girmez)
models/               MediaPipe .task modeli (repoya girmez)
```

Branch ve review kuralları: [BRANCH-KURALLARI.txt](BRANCH-KURALLARI.txt)
