# Operatör Yorgunluk ve Dikkat Analizi — Teknik Prototip

Webcam görüntüsünden operatörün yorgunluk ve dikkat durumunu gerçek zamanlı analiz eden kural tabanlı bilgisayarlı görü sistemi. Sistem operatörü dört durumdan birine ayırır: `uyanik`, `hafif_uykulu`, `yorgun`, `belirsiz`.

MediaPipe Face Landmarker her kare için 478 yüz noktası, 52 blendshape skoru ve 4×4 baş dönüş matrisi üretir. Ekip bu çıktılardan göz, ağız/esneme, baş duruşu ve görünürlük ölçümleri hesaplayıp **kural tabanlı** karar verir; sistem derin öğrenme modeli eğitmez.

> Görev takibi ClickUp'ta yürütülür. Görevlerin güncel ve tek doğru metni ClickUp'tadır.
> Ortak sözleşme, göz ölçümü, göz işaretleri, karar/histerezis ve toplu ölçüm main içindedir.
> Canlı sistem ve uyarı/JSON kodu da mevcuttur; fiziksel webcam demo doğrulaması ayrı izlenir.

## Mevcut durum (4 Aralık 2026)

- [G1 sözleşme ve veri hazırlığı](docs/goz/G1.md), [G2 göz ölçümü](docs/goz-olcumu.md),
  [G3 göz işaretleri](docs/goz/G3.md) ve [G4 karar/histerezis](docs/goz/G4.md) belgelenmiştir.
- Fold1 yerel çıkarımı tamamdır: 36 parquet ve 616.732 satır; ayrıntılar
  [Fold1 veri notundadır](docs/veri/Fold1.md). Ortak Drive teslimindeki 36 parquet ve
  bir etiket dosyası 4 Aralık’ta MD5 özetiyle doğrulanmıştır.
- Son kod doğrulamasında 296 test geçti, ffmpeg gerektiren mevcut 1 test atlandı.
  GitHub CI durumu [PR #20](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/pull/20) üzerinden izlenir.
- Göz çalışmalarını içeren [PR #20](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/pull/20)
  main’e birleştirilmiştir (`51bdbde`).
- [G5 göz seçimi](docs/goz/G5.md) dokuz Fold1–Fold2 denemesiyle yapıldı ve seçilen
  1,0 s / 0,15 eşikleri Fold3’te kontrol edildi. Yakalama ayarda %62,5, kontrolde
  %41,67; %80 hedefi karşılanmadı. Yanlış alarm her iki grupta ≤1/10 dk.
- [G6 final testi](docs/goz/G6.md), `v0.1` ile dondurulan main üzerinde Fold4'te
  tek kez tamamlandı: 36 video, 0 atlanan. Yanlış alarm 0,1788/10 dk (hedefe
  ulaşıldı); yakalama ve kişi içi ayrım %66,67 (iki %80 hedefine ulaşılamadı).
  [Göz teknik notu](docs/teknik-not/goz.md) ve sayısal sonuç özeti yayımlandı.
  Finalden sonra hiçbir eşik değiştirilmedi.

---

## Gereksinimler

- **Python:** 3.12 *(en az 3.10)*
- **Donanım:** Standart bir webcam *(canlı kullanım için)*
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
.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Paketleri kurun

```bash
pip install -e ".[dev]"
```

> Linux sunucu/masaüstü ortamlarında MediaPipe için `libegl1` ve `libgles2` sistem paketleri gerekebilir: `sudo apt-get install -y libegl1 libgles2`.

### 4. MediaPipe yüz modelini indirin

```bash
python scripts/get_model.py
```

Bu komut `models/face_landmarker.task` dosyasını otomatik olarak indirir *(model dosyası `.gitignore` kapsamındadır, repoya eklenmez)*.

---

## Çalıştırma Örnekleri

### Canlı Webcam ile Çalıştırma

Oturumun ilk 30 saniyesinde operatörün normal duruşu ve göz açıklığı kalibre edilir; ardından ekranda durum/uyarı gösterilir ve istenirse panel JSON akışı dosyaya yazılır:

```bash
python -m app.main --source 0
```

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
python -m pytest
ruff check . --select E4,E7,E9,F
```

---

## Karar Mantığı ve Uyarılar

Özellik modülleri karar vermez; kurallar işaret (`Isaret`) veya görünürlük oyu (`Vote`) üretir:

| İşaret / Oy | Güç / Tür | Tanım |
|---|---|---|
| `uzun_kapanma` | Güçlü | Göz eşik süreden uzun kesintisiz kapalı kalır |
| `perclos_yuksek` | Zayıf | Son pencerede PERCLOS eşiği aşar |
| `sik_esneme` | Zayıf | Son $N$ dakikada en az 2 esneme olur |
| `bas_dusmesi` | Güçlü | Baş hızla öne eğilir ve aynı anda gözler kapanır |
| `belirsiz` | Oy (`Vote`) | Yüz görünmüyor, görüntü karanlık ya da baş aşırı dönük |

**Karar öncelik sırası:**
1. En az bir güçlü işaret ya da iki farklı zayıf işaret varsa → `yorgun` *(ekranda yazı + kısa ses)*
2. Yüz kaybolduysa ama hemen öncesinde yorgunluk/baş düşmesi işareti varsa → `yorgun` kalır
3. Yüz yoksa, görüntü karanlıksa ya da baş aşırı dönükse → `belirsiz` *(uyarı yok)*
4. Tek zayıf işaret varsa → `hafif_uykulu` *(ekranda yazı)*
5. Hiçbiri yoksa → `uyanik` *(uyarı yok)*

Tüm eşik, pencere ve bekleme süreleri `config.toml` dosyasından okunur; panel JSON formatı [docs/panel-arayuzu.md](docs/panel-arayuzu.md) dosyasında belgelenmiştir.

---

## Proje Yapısı

```text
contracts.py          ortak veri tipleri (Frame, FaceObs, Features, Isaret, Vote, Decision)
config.toml           tüm modüllerin eşik ve süre ayarları
yorgunluk/            config.toml okuyucu ve doğrulayıcı
capture/              kare kaynağı (webcam/video) ve MediaPipe Face Landmarker sarmalayıcısı
features/             göz, ağız, baş açısı ve görünürlük ölçüm modülleri
rules/                işaret kuralları, belirsiz oyu ve histerezisli karar modülü
app/                  canlı döngü, iki seviyeli uyarı ve JSON Lines panel çıktısı
scripts/              model indirme, video→parquet çıkarımı, toplu çalıştırıcı ve bölme denetimi
eval/                 başarı hedefleri ve toplu ölçüm modülleri
tests/                birim testleri, entegrasyon testleri ve 6 sahte senaryo (tests/fixtures/)
labels/               Fold1–Fold4 etiket ve dönüş CSV dosyaları
docs/                 sözleşme, panel arayüzü, veri notları ve teknik notlar
data/                 yerel videolar ve .parquet dosyaları (repoya girmez)
models/               MediaPipe .task modeli (repoya girmez)
```

---

## Veri Kuralları ve Başarı Hedefleri

- Veri seti: [UTA-RLDD](https://sites.google.com/view/utarldd/home) (etiketler: `0` uyanık, `5` hafif uykulu, `10` uykulu).
- **Fold1 + Fold2:** Geliştirme ve eşik ayarı · **Fold3:** Kontrol · **Fold4:** Final test (sona kadar kapalı).
- **Ham videolar, `.parquet` dosyaları, yüz görüntüleri ve kişi adları repoya girmez.**

| Ölçüt | Hedef |
|---|---|
| Uyanık (`0`) videolarında 10 dakikadaki `yorgun` uyarısı | En fazla 1 |
| En az bir `yorgun` uyarısı çıkan uykulu (`10`) video oranı | En az %80 |
| Uykulu videosunda uyanık videosundan uzun `yorgun` süresi olan kişi oranı | En az %80 |
| Canlı webcam işlem hızı | En az 15 kare/sn |
| Uyarı gecikmesi (canlı sistem) | En fazla 2 sn |

Branch ve inceleme kuralları için: [BRANCH-KURALLARI.txt](BRANCH-KURALLARI.txt)
