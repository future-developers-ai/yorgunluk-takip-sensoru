# Operatör Yorgunluk Takip Sensörü — Teknik Not (v0.1)

> **Durum:** Bu belge dört bölümü (göz, ağız, baş, görünürlük) birleştirir.
> Final test (Fold4) `v0.1` üzerinde **tek kez** çalıştırıldı (bölüm 5.4): yanlış
> alarm hedefi karşılandı, **iki %80 hedefi karşılanmadı**.
> Hiçbir rakam tahmin edilerek yazılmamıştır. Her rakamın yanında onu üreten
> komut vardır; komutu belgelenmemiş rakamlar Ek'te ayrıca listelenmiştir.

## 1. Amaç

Prototip, webcam görüntüsünden operatörün durumunu dört sınıftan birine ayırır:
`uyanik`, `hafif_uykulu`, `yorgun`, `belirsiz`. MediaPipe Face Landmarker her
kare için 478 yüz noktası, 52 blendshape skoru ve başın 4×4 dönüş matrisini
verir. Karar **kural tabanlıdır**; model eğitilmez.

| Ölçüt | Hedef |
|---|---|
| Uyanık (0) videolarında 10 dakikadaki `yorgun` uyarısı | En fazla 1 |
| En az bir `yorgun` uyarısı çıkan uykulu (10) video oranı | En az %80 |
| Uykulu videosunda uyanıktan uzun `yorgun` süresi olan kişi oranı | En az %80 |
| Canlı webcam işlem hızı | En az 15 kare/sn |
| Uyarı gecikmesi | En fazla 2 sn |

Veri: UTA-RLDD (60 kişi, kişi başına 3 video, ≈10 dk; etiket 0/5/10 video
başınadır). Fold1–2 eşik ayarı, Fold3 kontrol, Fold4 yalnızca final test içindir.

## 2. Sistem nasıl çalışır

Akış: kare okuma ve MediaPipe (`capture/`) → özellikler (`features/`: göz, ağız,
baş, görünürlük) → işaretler ve oylar (`rules/`) → karar ve histerezis
(`rules/karar.py`) → uyarı ve JSON (`app/`). Veri tipleri `contracts.py`, parquet
sütun sözleşmesi `src/sozlesme.py` (71 sütun), tüm eşikler `config.toml`
içindedir. Kurallar ve ölçüm 15 kare/sn'de çalışır (ekip kararı).

**Kalibrasyon.** Her kişinin referansı kendi uyanık (0) videosunun ilk 60 sn'sinden
(canlıda ilk 30 sn) alınır ve aynı kişinin 5/10 videolarına aktarılır; kalibrasyon
kareleri ölçüme katılmaz. Başka kişiden referans alınmaz.

**Uyarı.** `hafif_uykulu` → ekranda yazı; `yorgun` → yazı + nabız gibi tekrarlayan ses (canlıda `[ses]`, `app/ses.py`); `uyanik` ve
`belirsiz` → uyarı yok. Aynı seviye `bekleme_s` dolmadan tekrarlanmaz; daha yüksek
seviyeye geçiş beklemeden uyarır. Panel çıktısı JSON Lines'tır; her satırda
`t_s`, `durum`, `neden`, `uyari` alanları bulunur (`docs/panel-arayuzu.md`).

## 3. Ölçümler

**Göz** (`features/eye.py`). `eyeBlinkLeft` ve `eyeBlinkRight` ortalaması.
Kapalı eşiği = `acik + kapali_esik_orani * (1 - acik)`; `acik` kalibrasyondaki
geçerli skorların medyanıdır. PERCLOS son 60 sn'deki geçerli karelerin kapalı
olanlarının oranıdır (kare oranı; süreyle ağırlıklı değil). Yüzsüz kareler paydaya
girmez. Kesintisiz kapanma süresi kaynak zaman damgalarından hesaplanır.

**Ağız** (`features/mouth.py`). `jawOpen` skoru `jaw_esik` üstünde **kesintisiz**
en az `min_sure_s` sürerse bir esneme sayılır; böylece kısa açılıp kapanan konuşma
esneme sayılmaz. Son `pencere_dk` dakikadaki esnemeler kayan pencerede tutulur.

**Baş** (`features/head.py`). Dönüş matrisinden `scipy` ile `yaw`, `pitch`, `roll`
(derece) çıkarılır; açılar kişinin kalibrasyondaki nötr duruşuna göredir, bu
yüzden kamera eğikliği düz bakışı kaydırmaz. `pitch` hızı (°/sn) ardışık geçerli
karelerden hesaplanır; canlıda isteğe bağlı EMA yumuşatma (`alfa=0,35`) vardır.

**Görünürlük** (`features/visibility.py`).

| Ölçüm | Tanım |
|---|---|
| `yuz_var` | MediaPipe o karede yüz buldu mu |
| `yuz_kayip_s` | İlk yüzsüz kareden bu yana kesintisiz süre (sn) |
| `parlaklik` | Gri görüntünün ortalaması (0–255) |

Telefonla çekilen videolarda döndürme bilgisi dosya üstbilgisinde olabilir;
çıkarım betiği `CAP_PROP_ORIENTATION_AUTO` ayarını açar (Fold4'te 36 videonun
16'sında bu bilgi vardır).

## 4. İşaretler ve karar

| İşaret | Güç | Üretildiği durum | Kural |
|---|---|---|---|
| `uzun_kapanma` | Güçlü | Göz `uzun_kapanma_s`'den uzun kesintisiz kapalı | `rules/` (göz) |
| `perclos_yuksek` | Zayıf | PERCLOS `perclos_esik`'i aşar | `rules/` (göz) |
| `sik_esneme` | Zayıf | Pencerede ≥ `sik_esneme_esik` esneme | `rules/esneme_isareti.py` |
| `bas_dusmesi` | Güçlü | `pitch` öne eğilme, `pitch` hızı **ve** göz kapalılığı eşikleri aynı anda aşılır | `rules/bas_dusmesi.py` |

Eşiğe eşit değer tetiklemez. Yüz yokken, görüntü karanlıkken ya da parlaklık
geçersizken yeni işaret üretilmez. Kitap okur gibi baş eğik ama göz açıksa
`bas_dusmesi` çıkmaz.

**Karar sırası:** (1) bir güçlü ya da iki **farklı** zayıf işaret → `yorgun`;
(2) yüz kaybından hemen önce geçerli yorgunluk işareti varsa `yorgun` korunur;
(3) diğer belirsiz oylar → `belirsiz`; (4) en az bir zayıf işaret → `hafif_uykulu`;
(5) aksi halde `uyanik`. Aynı zayıf işaretin tekrarı iki farklı işaret sayılmaz.

**Histerezis.** Yeni durum `giris_s` (X) boyunca sürerse, mevcut durum `cikis_s` (Y)
boyunca yoksa onaylanır.

**`belirsiz` oyu** (`rules/belirsiz.py`): yüz kaybı `yuz_kayip_s`'yi aşarsa
(`yuz_yok`), parlaklık `parlaklik_esik` altındaysa (`karanlik`), kalibre `|yaw|`
`yaw_esik_derece` üstündeyse (`bas_asiri_donuk`). Oy yorgunluk kararını ezmez.

### Seçilen son eşikler (`config.toml`, G5)

Fold1–2 üzerinde seçildi, Fold3 yalnızca kontrol için kullanıldı.

| Bölüm | Parametre | Başlangıç | Seçilen | Kim |
|---|---|---:|---:|---|
| `[eye]` | `uzun_kapanma_s` | — | 1,0 sn | Işıl |
| `[eye]` | `perclos_esik` | — | 0,15 | Işıl |
| `[eye]` | `kapali_esik_orani` | 0,5 | 0,5 (değişmedi) | Işıl |
| `[mouth]` | `jaw_esik` / `min_sure_s` | 0,5 / 1,0 sn | 0,5 / 1,0 sn (değişmedi) | Sena |
| `[mouth]` | `pencere_dk` / `sik_esneme_esik` | — | 3,0 dk / 2 | Sena |
| `[karar]` | `giris_s` (X) / `cikis_s` (Y) | 0,5 / 2,0 sn | 1,5 / 3,0 sn | Sena |
| `[uyari]` | `bekleme_s` | 10,0 sn | 30,0 sn | Sena |
| `[head]` | `pitch_esik_derece` | 20,0° | 15,0° | Casım |
| `[head]` | `pitch_hiz_esik` | 15,0°/sn | 10,0°/sn | Casım |
| `[head]` | `goz_kapali_esik` | 0,50 | 0,45 | Casım |
| `[visibility]` | `parlaklik_esik` / `yuz_kayip_s` | 40 / 1,0 sn | 40 / 1,0 sn (değişmedi) | Behlül |
| `[visibility]` | `yaw_esik_derece` | 60° | 60° (denenmedi) | Behlül |

Tablo, `main` üzerindeki birleşik `config.toml` ile eşleşir (4 Aralık, `v0.1`
ile dondurulan sürüm). Final testten sonra hiçbir eşik değiştirilmemiştir.

## 5. Sonuçlar

### 5.1 Başlangıç eşikleriyle, ayar grubu (Fold1–2, 24 kişi, 72 video)

Komut: `python scripts/run_rules.py --split ayar --parquet <Fold1-2 klasörü>`

| Ölçüt | Sonuç | Hedef | Durum |
|---|---|---|---|
| Uyanık videolarda yanlış alarm | 0,00 / 10 dk | ≤ 1 | karşılandı |
| Uykulu video yakalama | %37,5 (9/24) | ≥ %80 | karşılanmadı |
| Kişi içi ayrım | %37,5 | ≥ %80 | karşılanmadı |
| Kişi içi sıralama | %12,5 | raporlanır | — |
| `belirsiz` oranı | %0,5 | raporlanır | — |

### 5.2 G5 eşik seçimi

**Göz** (Fold1–2, 9 aday; seçim kuralı sonuçtan önce yazıldı: önce yanlış alarm
≤ 1/10 dk, sonra yakalama, ayrım). Komut:
`python scripts/g5_goz.py --workers 6 --kontrol --uygula`

| Kapanma (sn) | PERCLOS | Yanlış alarm / 10 dk | Yakalama = ayrım | Sıralama |
|---|---|---|---|---|
| **1,0** | **0,15** | 0,0455 | **%62,5** | %37,5 |
| 1,0 | 0,10 | 0,0455 | %62,5 | %41,7 |
| 1,0 | 0,05 | 0,0455 | %62,5 | %50,0 |
| 1,5 | 0,15 | 0,0455 | %58,3 | %20,8 |
| 2,0 | 0,15 | 0,0455 | %50,0 | %20,8 |

Yukarıda dokuz adayın beşi gösterilmiştir; tamamı `docs/goz/G5.md` içindedir.
Kapanmayı 1,5 sn'den 1,0 sn'ye indirmek yakalamayı %58,3'ten %62,5'e çıkardı.
PERCLOS'u düşürmek yakalamayı artırmadığı için eşitlikte 0,15 korundu.

**Görünürlük** (Behlül). Komut: `python scripts/g5_belirsiz.py <Fold1-2 klasörü>`

| Parametre | Değer | `belirsiz` oranı |
|---|---|---|
| Parlaklık eşiği | 30 / **40** / 60 | %0,3 / **%0,5** / %5,6 |
| Yüz kaybı süresi | 0,5 / **1,0** / 2,0 sn | %0,5 / **%0,5** / %0,4 |

Yakalama, alarm ve ayrım değerleri bu denemelerin hiçbirinde değişmedi. Parlaklık
60, `belirsiz` oranını %5,6'ya çıkardığı için seçilmedi; mevcut değerler korundu.

**Baş** (Casım; 72 video, 15 kare/sn, 10 sn bekleme):

| `pitch` / hız / göz | Uyanık yanlış alarm / 10 dk | Sınıf 5 | Sınıf 10 |
|---|---:|---:|---:|
| **15° / 10 °/sn / 0,45** | 0,045 | 5/24 | **6/24** |
| 20° / 15 °/sn / 0,50 (başlangıç) | 0,000 | 2/24 | 1/24 |
| 25° / 25 °/sn / 0,60 | 0,000 | 0/24 | 1/24 |

Altı adayın tamamı `bas.md` kaynağındadır. Seçilen aday sınıf 10'da en çok
videoyu yakaladı; yanlış alarm 1/10 dk altında kaldı.

**Ağız** (Sena). Uyanık videolarda `sik_esneme` yanlış işareti: Fold1–2'de 0/24.
`giris_s=1,5` / `cikis_s=3,0` ile `belirsiz` oranı %0,4 → %0,2'ye indi, yanlış
alarm 0,05 / 10 dk oldu.

### 5.3 Seçilen eşiklerle: ayar (Fold1–2) ve kontrol (Fold3)

Tüm G5 seçimleri birleşik config ile, Işıl'ın birleşik hattında ölçüldü
(`python scripts/g5_goz.py --workers 6 --kontrol --uygula`). Fold3 12 kişi, 36 video;
seçimden sonra **bir kez** çalıştırıldı, sonuca bakarak eşik değiştirilmedi.

| Ölçüt | Fold1–2 | Fold3 | Hedef | Fold3 durumu |
|---|---|---|---|---|
| Yanlış alarm / 10 dk | 0,0455 | 0,2485 | ≤ 1 | ulaşıldı |
| Uykulu video yakalama | %62,5 | %41,7 | ≥ %80 | **ulaşılamadı** |
| Kişi içi ayrım | %62,5 | %41,7 | ≥ %80 | **ulaşılamadı** |
| Kişi içi sıralama | %37,5 | %33,3 | raporlanır | raporlandı |
| `belirsiz` oranı | %0,21 | %3,29 | raporlanır | raporlandı |

Başlangıç eşikleriyle Fold3 yakalaması %33,3 idi (`python scripts/run_rules.py
--split kontrol --parquet <Fold3 klasörü>`); ayar kontrol grubunda %33,3 → %41,7
iyileşme sağladı ama %80 hedefinin yarısına bile ulaşmadı. Fold1–2 ile Fold3
arasındaki fark (%62,5 → %41,7) bir **genelleme sınırlılığıdır**. `belirsiz`
oranı kontrol grubunda ayar grubundan yaklaşık 16 kat yüksektir; nedeni
bilinmiyor (Fold3 üzerinde ayar yapılmaması için neden dökümü çıkarılmadı).

### 5.4 Final test (Fold4, tek koşu)

4 Aralık 2026'da `main` (`51bdbde`) alındı, bütün G5 ayarlarının birleştiği ve G5
kontrolündeki ayar özetiyle eşleştiği doğrulandı, `v0.1` etiketi GitHub'a gönderildi.
Fold4 (12 katılımcı, 36 video, atlanan yok) **tek koşuda** işlendi; ilk Fold4
okumasından önce kalıcı bir başlatma kaydı yazıldı. Eşikler testten sonra
değiştirilmedi ve bu sonuç finaldir. Komut: `python scripts/g6_final.py --calistir`
(sayısal özet: `docs/goz/G6-sonuclar.json`; ayrıntı: `docs/goz/G6.md`).

| Ölçüt | Hedef | Ölçülen | Sonuç |
|---|---|---|---|
| Uyanık videolarda yorgun uyarısı / 10 dk | ≤ 1 | 0,1788 | **ulaşıldı** |
| Uykulu video yakalama | ≥ %80 | %66,67 (8/12) | **ulaşılamadı** |
| Kişi içi ayrım | ≥ %80 | %66,67 (8/12) | **ulaşılamadı** |
| Kişi içi sıralama (0 < 5 < 10) | raporlanır | %25,00 | raporlandı |
| `belirsiz` oranı | raporlanır | %0,00 | raporlandı |

Karşılaştırma (yakalama): Fold1–2 %62,5 → Fold3 %41,7 → Fold4 %66,7. Fold4'ün
Fold3'ten yüksek çıkması eşiklerin kontrol grubuna göre ayarlandığı anlamına
gelmez: Fold3 sonucuna bakılarak eşik değiştirilmemiştir. Her grup 12 kişidir ve
bir kişi %8,3 eder; farklar bu büyüklükte örneklemde dikkatle yorumlanmalıdır.
Hedefe yaklaşıldı ama %80'e ulaşılamadı; ayar ve final testle sonuç aynı yönde
(hedefin altında) çıktığı için sonuç dürüstçe böyle raporlanır.

Fold4'te `belirsiz` oranı %0,00, Fold3'te %3,29 idi. Bu fark, bölüm 6'daki
"Fold3'te `belirsiz` kuralı daha sık tetiklendi" gözleminin Fold3'e özgü
olduğunu gösterir; nedeni yine bilinmiyor.

### 5.5 Hız ve gecikme

- **Hız:** gerçek yüz videosu, uçtan uca, 120 kare: **24,7 kare/sn** (hedef ≥ 15);
  ortalama / medyan / p95 kare süresi 22,7 / 20,1 / 36,6 ms. Komut:
  `python -m app.perf`. Donanım: Intel64, 12 mantıksal çekirdek, 7,7 GB RAM.
  Bu ölçüm **video dosyasıdır**, canlı webcam değildir.
- **Gecikme:** 7 adımlı **otomatik** uçtan uca doğrulamada (10 Hz akış, G5 eşikleri)
  7 adımın tamamında beklenen durum üretildi; en yüksek uyarı gecikmesi 1,5 sn
  (hedef ≤ 2): normal bakış `uyanik` (0,0 sn), 2 esneme `hafif_uykulu` (1,1 sn),
  3 sn göz kapama `yorgun` (1,5 sn), hızlı baş düşmesi + göz kapalı `yorgun`
  (0,1 sn), kitap okur gibi bakış `uyanik` (yanlış alarm yok), yüzü elle kapama
  `belirsiz` (1,1 sn), ışığı kapama `belirsiz` (0,0 sn).
  **Fiziksel webcam ile ekip önünde canlı demo henüz yapılmamıştır.**

## 6. Sınırlar

- **Gözlük:** Veri setinde gözlüklü kişilerin göz ölçümüne etkisi **ölçülmedi**;
  bu konuda repoda kanıt yoktur.
- **Işık:** Parlaklık tüm karenin ortalamasıdır. Arka plan aydınlık, yüz karanlıksa
  (ters ışık) `karanlik` oyu çıkmayabilir. `belirsiz` kuralı Fold3'te Fold1–2'ye
  göre yaklaşık 16 kat daha sık tetiklendi; nedeni bilinmiyor.
- **Kamera açısı:** Kamera mesafesi ve oturuş değişikliği perspektiften ±3–8° açı
  kayması yaratabilir; kalibrasyon düz bakışı ±10° içinde tutar. Yaw eşiği (60°),
  yaw'ı üreten kalibrasyon modülüne bağlıdır ve ayrıca denenmemiştir.
- **UTA kare hızı:** Fold1–2'deki 72 videonun kaynak kare hızı 12 ile 30,17 kare/sn
  arasındadır; çoğu ≈30'dur, **5 video 15 kare/sn'nin altındadır** (en düşüğü 12,0)
  (`labels/Fold1.csv`, `labels/Fold2.csv`). Sistem 15 kare/sn'ye indirir, kaynak
  daha yavaşsa kare atılmaz (`docs/sozlesme.md`). Düşük kare hızının sonuca etkisi
  ayrıca ölçülmedi. PERCLOS kare oranıdır; değişken kare hızında süreyle
  ağırlıklı orandan farklı olabilir.
- **Etiketler video başına tek:** 0/5/10 bütün videoyu kapsar. Kare bazında
  `hafif_uykulu` ve `belirsiz` geçişleri veriyle doğrulanamaz; `belirsiz` için
  ayrı etiket yoktur. Bu yüzden hedefler video düzeyinde tanımlıdır.
- **Esneme:** Operatör elini ağzının önüne koyarsa `jawOpen` düşebilir ve esneme
  kaçırılabilir. `sik_esneme` tek başına zayıf işarettir; `yorgun` için ikinci
  bir işaret gerekir.
- **Küçük örneklem:** Ayar 24, kontrol 12 kişidir; sonuçlar ±birkaç kişilik
  değişimle yüzde olarak büyük oynar (12 kişide bir kişi %8,3'tür).
- **Başarı hedefleri:** Yakalama ve kişi içi ayrım hedefi (%80) hiçbir grupta
  **karşılanmadı**: Fold1–2'de %62,5, Fold3'te %41,7, final testte (Fold4) %66,7.
  Yanlış alarm hedefi (≤ 1 / 10 dk) üç grupta da karşılandı.
- **Sınıf 5:** Kişi içi sıralama (0 < 5 < 10) yalnızca %25 (Fold4); hafif uykulu
  ile uyanık/uykulu arasındaki ayrım güvenilir değildir.

## 7. Kapsam notu

Bu prototip gönüllülerle test edilmemiştir. Gönüllü testi etik onaydan sonra
2. aşamada yapılacaktır.

## Ek: Rakam – komut dizini

| Rakam | Komut | Durum |
|---|---|---|
| 5.1 başlangıç, ayar grubu | `python scripts/run_rules.py --split ayar --parquet <klasör>` | çalıştırıldı (2 Aralık) |
| 5.2 göz (9 aday) ve 5.3 birleşik sonuç | `python scripts/g5_goz.py --workers 6 --kontrol --uygula` | çalıştırıldı (4 Aralık); özet `docs/goz/G5-sonuclar.json` |
| 5.2 görünürlük | `python scripts/g5_belirsiz.py <klasör>` | çalıştırıldı (2 Aralık) |
| 5.3 başlangıç Fold3 | `python scripts/run_rules.py --split kontrol --parquet <klasör>` | çalıştırıldı (2 Aralık, bir kez) |
| 5.5 hız | `python -m app.perf` | çalıştırıldı |
| 5.4 final test | `python scripts/g6_final.py --calistir` | çalıştırıldı (4 Aralık, tek koşu); özet `docs/goz/G6-sonuclar.json` |
| 5.2 baş tablosu (6 aday) | — | **komut `bas.md`'de yazılı değil; Casım eklemeli** |
| 5.2 ağız rakamları | — | **komut `agiz.md`'de yazılı değil; Sena eklemeli** |
| 5.5 7 adımlı gecikme doğrulaması | — | **komut `bas.md`'de yazılı değil; Casım eklemeli** |
