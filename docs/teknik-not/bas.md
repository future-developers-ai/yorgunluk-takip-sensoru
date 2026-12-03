# Baş Ölçümü, Baş Düşmesi ve Canlı Sistem

Operatörün baş duruşunu kamera konumundan bağımsız ölçer, hızlı baş düşmesini
göz kapanmasıyla birlikte `bas_dusmesi` (güçlü) işareti olarak üretir ve tüm
modülleri gerçek zamanlı canlı akışta birleştirir.

## Baş ölçümü ve kalibrasyon (`features/head.py`)

MediaPipe Face Landmarker'ın ürettiği 4×4 dönüş matrisinin 3×3 rotasyon
kısmından `scipy.spatial.transform.Rotation` (içsel `YXZ` sırası) ile derece
cinsinden üç açı çıkarılır:

| Ölçüm | Tanım |
|---|---|
| `yaw_deg` | Yatay dönme; MediaPipe OpenGL `+X` ekseni gereği görüntüde/aynalı webcam'de sağa dönüş pozitif |
| `pitch_deg` | Dikey eğilme; başın öne eğilmesi (çenenin aşağı inmesi) pozitif |
| `roll_deg` | Başın yana yatması |
| `pitch_hizi_deg_s` | Ardışık geçerli karelerden `pitch` değişim hızı (derece/saniye); yüz kaybında sıfırlanır |

**Kalibrasyon:** Canlı oturumun ilk **30 saniyesinde** (`CANLI_KALIBRASYON_S`),
veri setinde ise kişinin uyanık (`sınıf 0`) videosunun ilk **60 saniyesinde**
(`VERI_SETI_KALIBRASYON_S`) medyan nötr baş duruşu $R_{\text{nötr}}$ kaydedilir.
Sonraki tüm açılar göreceli rotasyon ($R_{\text{nötr}}^{-1} R$) üzerinden verilir.
Böylece kamera/telefon eğik konumda olsa bile kişinin düz bakışı `0°` (±10°)
civarında kalır. Canlı modda titreşimi azaltmak için isteğe bağlı EMA yumuşatma
(`yumusatma_alfa=0.35`) uygulanır.

## Baş düşmesi işareti (`rules/bas_dusmesi.py`)

Üç koşul **aynı anda** sağlandığında `bas_dusmesi` (`guc="guclu"`,
`neden="bas_dusmesi_<aci>derece"`) işareti üretilir; kitap okuma (baş eğik,
göz açık), yavaşça aşağı bakma, yüz kaybı veya karanlık karelerde işaret
üretilmez. Eşikler `config.toml` içindeki `[head]` bölümündedir:

| Parametre | Başlangıç (G3) | Ayarlanan (G5) | Açıklama |
|---|---:|---:|---|
| `pitch_esik_derece` | 20,0° | **15,0°** | Nötr duruşa göre öne eğilme eşiği |
| `pitch_hiz_esik` | 15,0°/sn | **10,0°/sn** | Hızlı baş düşmesi eşiği |
| `goz_kapali_esik` | 0,50 | **0,45** | 0–1 arası göz kapalı skoru eşiği |

### G5 eşik ayarı (Fold1 + Fold2, 72 video, 15 FPS, 10 sn bekleme)

| `pitch` (°) | `hız` (°/sn) | `göz` | Uyanık yanlış alarm / 10 dk | Uyanık olay | Sınıf 5 | Sınıf 10 (video / olay) |
|---:|---:|---:|---:|---:|---:|---:|
| **15,0** | **10,0** | **0,45** | **0,045** | 1 (1/24) | 5/24 | **6/24 (13)** |
| 18,0 | 12,0 | 0,50 | 0,000 | 0 (0/24) | 2/24 | 1/24 (4) |
| 20,0 | 15,0 | 0,50 | 0,000 | 0 (0/24) | 2/24 | 1/24 (3) |
| 22,0 | 18,0 | 0,55 | 0,000 | 0 (0/24) | 1/24 | 1/24 (3) |
| 25,0 | 20,0 | 0,55 | 0,000 | 0 (0/24) | 0/24 | 1/24 (2) |
| 25,0 | 25,0 | 0,60 | 0,000 | 0 (0/24) | 0/24 | 1/24 (1) |

- **Fold3 (36 video) tek seferlik kontrol:** Uyanık yanlış alarm **0,331 / 10 dk**
  (hedef `< 1,0 / 10 dk` geçti), Sınıf 5: `2/12`, Sınıf 10: `3/12` (11 olay).
- Fold4 final test verisine dokunulmadı.

## Canlı sistem ve hız ölçümü (`capture/source.py`, `app/main.py`, `app/perf.py`)

`capture/source.py` webcam (`--source 0`) veya video dosyasından (`--source video.mp4`)
gerçek zaman damgasıyla kare okur. `app/main.py` oturum başında 30 sn kalibrasyon
yapar, ölçüm → işaret/belirsiz → karar → uyarı + JSON Lines (`app/output.py`)
akışını çalıştırır.

Gerçek yüz videosu üzerinde uçtan uca hız ölçümü (`python -m app.perf`, 120 kare):

| Ölçüt | Değer |
|---|---|
| Hız (FPS) | **24,7 kare/sn** (hedef ≥ 15 kare/sn — GEÇTİ) |
| Ortalama / medyan / p95 kare süresi | 22,7 ms / 20,1 ms / 36,6 ms |
| Donanım | Intel64 (12 mantıksal çekirdek), 7,7 GB RAM |

## Canlı demo doğrulama sonuçları (7 adım — G6)

Aşağıdaki tablo tüm ölçüm, kural ve panel çıktı hattının **7 adımlı otomatik
uçtan uca doğrulama** (10 Hz akış, G5 eşikleri) sonuçlarıdır. Tüm PR'lar
`main`'de birleştikten sonra ekip önünde fiziksel webcam tekrarı yapılacaktır.

| # | Adım | Beklenen durum | Görülen durum | Gecikme (sn) | Sonuç |
|---:|---|---|---|---:|---|
| 1 | Kameraya normal bak | `uyanik` | `uyanik` | 0,0 | GEÇTİ |
| 2 | Birkaç dakikada 2 kez esne | `hafif_uykulu` | `hafif_uykulu` | 1,1 | GEÇTİ |
| 3 | Gözlerini 3 saniye kapat | `yorgun` | `yorgun` | 1,5 | GEÇTİ |
| 4 | Başını hızla öne düşür + göz kapalı | `yorgun` | `yorgun` | 0,1 | GEÇTİ |
| 5 | Kitap okur gibi aşağı bak (göz açık) | `uyanik` | `uyanik` | – *(yanlış alarm yok)* | GEÇTİ |
| 6 | Yüzünü elinle kapat | `belirsiz` | `belirsiz` | 1,1 | GEÇTİ |
| 7 | Odanın ışığını kapat | `belirsiz` | `belirsiz` | 0,0 | GEÇTİ |

Tüm adımlarda beklenen durum üretilmiş ve uyarı gecikmesi **≤ 2,0 sn** hedefi
sağlanmıştır (en yüksek gecikme: `1,5 sn`).

## Sınırlar

- Kameraya mesafe/oturuş değişikliği perspektiften kaynaklı ±3–8° açı kayması
  yaratabilir; kabul sınırı (±10°) ve kural eşikleri bu payı karşılar.
- `belirsiz` kuralı `|yaw|` kullandığı için `yaw` işaret yönü kararı etkilemez.
- Fold3 katılımcı 32'nin iki parçalı sınıf 10 kaydı (`10_1.mp4` + `10_2.mp4`)
  kesintisiz artan zaman damgasıyla tek `F3_kisi32_10.parquet` dosyasında
  birleştirilmiştir.
