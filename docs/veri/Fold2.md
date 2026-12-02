# Fold2 veri notu (geliştirme ve ayar verisi)

Kontrol tarihi: 1 Aralık 2026.

- Yerel veri dizini: `data/uta/Fold2/` (Git tarafından izlenmez).
- Kaynak arşivler: `Fold2_part1.zip` ve `Fold2_part2.zip` (~23,5 GB).
- Katılımcı sayısı: **12** (13–24).
- Video sayısı: **36**; kişi başına **3** video.
- Sınıflar: `0` (uyanık), `5` (hafif uykulu), `10` (uykulu).
- Dosya uzantıları: `.mp4` 19, `.MOV` 14, `.mov` 3.
- Kullanım amacı: Fold1 ile birlikte geliştirme ve eşik ayarı.

| Katılımcı | Video sayısı | Sınıflar |
|---|---:|---|
| 13 | 3 | 0, 5, 10 |
| 14 | 3 | 0, 5, 10 |
| 15 | 3 | 0, 5, 10 |
| 16 | 3 | 0, 5, 10 |
| 17 | 3 | 0, 5, 10 |
| 18 | 3 | 0, 5, 10 |
| 19 | 3 | 0, 5, 10 |
| 20 | 3 | 0, 5, 10 |
| 21 | 3 | 0, 5, 10 |
| 22 | 3 | 0, 5, 10 |
| 23 | 3 | 0, 5, 10 |
| 24 | 3 | 0, 5, 10 |

## Resmi Kullanım Şartları (UTA-RLDD)

Kaynak sayfa: https://sites.google.com/view/utarldd/home

- **Atıf (Citation) Şartı:** UTA-RLDD veri tabanı kullanılarak elde edilen sonuçları, analizleri veya araştırmaları raporlayan tüm belgelerde (yayın, sunum, poster vb.) aşağıdaki makaleye atıf yapılması zorunludur:
  - *Reza Ghoddoosian, Marnim Galib, Vassilis Athitsos*, **"A Realistic Dataset and Baseline Temporal Model for Early Drowsiness Detection"** (arXiv:1904.07312, CVPRW 2019 — Vision-Learning-Mining Lab, University of Texas at Arlington).
- **Değerlendirme Kuralı:** Karşılaştırılabilirlik için 5 katlı çapraz doğrulama önerilir; projemizde Fold1 ve Fold2 yalnızca geliştirme/ayar için, Fold3 kontrol için, Fold4 ise final test için ayrılmıştır.
- **Gizlilik:** Ham videolar ve yüz görüntüleri herkese açık GitHub reposuna kesinlikle gönderilmez.

## Kontroller

- **Video bütünlüğü ve etiketler:** 36 videonun tamamı açıldı; her katılımcıda `0`, `5`, `10` sınıflarına ait 3 video mevcuttur. Meta veriler `labels/Fold2.csv` dosyasına kaydedildi.
- **Yön (Orientation) kontrolü:** OpenCV `CAP_PROP_ORIENTATION_AUTO` açıkken 36 videonun ilk kare ve örnek kareleri MediaPipe ile sayısal olarak denetlendi; 14 videoda üstbilgi döndürme açısı (`90°` veya `270°`) mevcut olup otomatik döndürme sonrasında 36 videonun tamamının dik olduğu doğrulandı.
- **`.gitignore` kontrolü:** `data/` kuralı ile 36 videonun tamamının Git dışı bırakıldığı `git status` ile doğrulandı.
