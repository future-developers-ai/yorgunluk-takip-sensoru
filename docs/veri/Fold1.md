# Fold1 veri hazırlığı

İlk hazırlık kontrolü: 27 Kasım 2026. Son belge güncellemesi: 4 Aralık 2026.

- Yerel veri dizini: `data/uta/Fold1/`.
- Kaynak arşivler: `Fold1_part1.zip` ve `Fold1_part2.zip`.
- Katılımcı sayısı: **12** (01–12).
- Video sayısı: **36**; kişi başına **3** video.
- Sınıflar: `0` (uyanık), `5` (hafif uykulu), `10` (uykulu).
- Fold1 geliştirme ve eşik ayarı için kullanılır.

| Katılımcı | Video sayısı | Sınıflar |
|---|---:|---|
| 01 | 3 | 0, 5, 10 |
| 02 | 3 | 0, 5, 10 |
| 03 | 3 | 0, 5, 10 |
| 04 | 3 | 0, 5, 10 |
| 05 | 3 | 0, 5, 10 |
| 06 | 3 | 0, 5, 10 |
| 07 | 3 | 0, 5, 10 |
| 08 | 3 | 0, 5, 10 |
| 09 | 3 | 0, 5, 10 |
| 10 | 3 | 0, 5, 10 |
| 11 | 3 | 0, 5, 10 |
| 12 | 3 | 0, 5, 10 |

## Kontroller

Hazırlık öncesinde D: sürücüsünde 65,4 GB boş alan vardı; 55 GB koşulu
sağlandı. Çıkarma sonrasında yaklaşık 40,7 GB boş alan kaldı.

Çıkarılan 36 videonun tamamı mevcut ve boş değildir. Dosya boyutları ZIP
kayıtlarıyla tek tek eşleşmektedir. Bu kontrol video çözme/oynatma veya
arşiv CRC doğrulaması değildir. Görüntü yönü ve çıkarım kontrolleri daha sonra
G2 kapsamında tamamlandı; sonuçlar aşağıdadır.

`main` dalında bulunan `.gitignore` içindeki `data/` kuralı bütün 36 videoyu
kapsamaktadır. `git check-ignore --stdin` ile doğrulandı. Video dosyaları
Git tarafından izlenmez; yalnızca bu veri notu repoya gönderilir.

## G2 — Fold1 işleme sonucu (1 Aralık 2026)

- Çalışma dizini: D:\yorgunluk-takip-sensoru.
- Kaynak: data/uta/Fold1/; 12 katılımcı, kişi başına 0/5/10 sınıflarında üç video.
- 36 videonun tamamı scripts/extract.py içindeki çıkarım fonksiyonuyla işlendi.
- İlk kareler OpenCV otomatik yön düzeltmesiyle açıldı ve 36 videonun ilk kare
  önizlemesinde görüntü yönleri görsel olarak kontrol edildi.
- 36 parquet üretildi; toplam 616.732 satır. Her dosyanın satır sayısı kendi
  kaynak videosunun OpenCV kare metadatasıyla bire bir eşleşiyor. Kare atlanmadı,
  görüntü yeniden boyutlandırılmadı. Yüz bulunmayan karelerin satırları korundu.
- Parquet sütunları ve değerleri src.sozlesme.dogrula ile doğrulandı.
- labels/Fold1.csv 36 satır içeriyor. Sütunlar: katilimci, video, sinif, sure_sn, fps.
  Her katılımcıda yalnızca 0, 5 ve 10 sınıfları var. Süre, kaynak kare sayısı / FPS
  olarak hesaplandı; bu bilgiler OpenCV kaynak metadatasına dayanır.
- Parquet çıktıları: data/parquet/Fold1/.
- Toplu teslim raporu: data/reports/Fold1/teslim_kontrol.json.
- Kaynak metadata ve dosya bazındaki sonuçlar: data/reports/Fold1/.
- Ham videoların ve gerçek parquet dosyalarının tamamı Git tarafından dışlanıyor.
- Python ortamı: .venv/. G4 dahil `4be1cca` kontrolünde bütün repoda
  198 test geçti, ffmpeg gerektiren mevcut 1 test atlandı; repo ruff denetimi geçti.
- Ortak Drive teslimi 4 Aralık 2026'da doğrulandı: 36 farklı parquet ve bir
  Fold1.csv dosyasının adı, bayt boyutu ve MD5 özeti yerel doğrulanmış paketle eşleşiyor.
- Parquetler [Fold1/Fold1](https://drive.google.com/drive/folders/1aBMCaxXqzmifb-s_I1kPUWdAndErqGJj),
  etiket [labels (1)](https://drive.google.com/drive/folders/183Gof5lZg-CUOWmBnTjdT02vGw7GQ83j)
  klasöründedir. Eksik gerekli dosya yoktur; tekrar yükleme yapılmadı.
- F1_kisi01_5.parquet adında farklı içerikli ek bir kopya da bulunmaktadır.
  Yerel paketle eşleşen doğru kopya ayrıca mevcut; ek dosya silinmedi.
  Doğru kopyanın MD5'i: `4f3ab037ba76e9ef2ad5b42a1b958d9d`.
- Doğrulama kaydı: data/reports/Fold1/drive_dogrulama.json (yerelde, Git dışında).
  Önceki teslim raporunun sabit `uploaded_to_shared_folder=false` alanı uzak
  klasörün güncel durumunu sorgulamaz; bu yeni doğrulamayla karıştırılmamalıdır.

Yeniden kontrol (proje kökünden):

```powershell
.\.venv\Scripts\python.exe data/reports/Fold1/teslim_kontrol.py
```

Çıkarımı başlatmak veya mevcut dosyaları doğrulayarak devam etmek için:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_fold1.py --workers 6
```

Yerel veri ve raporlar Git'e eklenmez. Kod ve etiket dosyası `goz` dalında,
[PR #20](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/pull/20)
üzerinden gönderilmiştir. PR taslaktır; ekip incelemesi ve ana dala birleştirme beklemektedir.
[4be1cca için GitHub CI](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/actions/runs/46733137154)
başarılıdır. GitHub'a kod yüklemek, ortak Drive klasörüne veri tesliminin yerine geçmez.
