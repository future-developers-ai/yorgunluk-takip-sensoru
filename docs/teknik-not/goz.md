# Göz ölçümü, işaretler ve karar kuralı

Görev: [G6 Işıl — Final test ölçümü ve göz notu](https://app.clickup.com/t/z8rzdgcbaq).

**Durum: G6 final ölçümü 4 Aralık 2026'da tamamlandı.** Eşikler main commit'i
`51bdbde` üzerinde `v0.1` etiketiyle donduruldu. Fold4 tek kez çalıştırıldı;
sonuçlar aşağıdadır. Final testten sonra hiçbir eşik değiştirilmedi.

## Kullanılan skorlar ve kalibrasyon

MediaPipe `eyeBlinkLeft` ve `eyeBlinkRight` skorlarının ortalaması kullanılır:
`(sol + sag) / 2`. Skor 0–1 aralığındadır; yüksek değer daha kapalı gözü temsil eder.
Yüz/skor kaybında ölçüm `None` olur ve kesintisiz kapanma sıfırlanır.

Canlı oturumda ilk 30 saniye, veri setinde kişinin uyanık (0) videosunun ilk
60 saniyesi kalibrasyondur. Açık göz referansı bu aralıktaki geçerli skorların
medyanıdır. Kapalı sınırı `referans + kapali_esik_orani * (1 - referans)` ile
hesaplanır. Aynı kişinin 5 ve 10 videolarına bu referans aktarılır; başka kişiden
referans alınmaz. Kalibrasyon kareleri PERCLOS ve başarı ölçümüne katılmaz.

PERCLOS, son 60 saniyedeki geçerli ölçüm karelerinin kapalı olanlarının oranıdır.
Yüzsüz kareler açık göz varsayılmaz ve paydaya girmez. Bu hesap süreyle ağırlıklı
değil kare oranıdır; toplu değerlendirmede kaynak zamanıyla 15 kare/sn örneklenir.
Kesintisiz kapanma süresi kaynak zaman damgalarının farkından saniye olarak hesaplanır.

## Göz işaretleri

- Süre `[eye].uzun_kapanma_s` değerini aşarsa `uzun_kapanma`, güçlü işarettir.
- PERCLOS `[eye].perclos_esik` değerini aşarsa `perclos_yuksek`, zayıf işarettir.
- Eşiğe eşit değer tetiklemez. İlk aşılma karesinde işaret çıkar ve koşul sürerken yenilenir.
- `neden`, tetikleyen değeri içerir; süre tek ondalığa yuvarlanmaz.
- Yüz yokken, parlaklık eksik/geçersizken veya ortak karanlık eşiğinin altındayken
  yeni göz işareti üretilmez. Kalibrasyondaki eksik ölçümler tetiklemez.

## Birleştirme ve histerezis

Karar modülü göz, ağız ve baş işaretlerini aynı zaman penceresinde birleştirir:

1. Bir güçlü veya iki **farklı** zayıf işaret: `yorgun`.
2. Yüz kaybından hemen önce geçerli yorgunluk işareti: geçici olarak `yorgun` korunur.
3. Diğer belirsiz oyları: `belirsiz`.
4. Bir zayıf işaret: `hafif_uykulu`.
5. Hiçbiri: `uyanik`.

Aynı zayıf işaretin tekrarları iki farklı işaret sayılmaz. Eski işaretin yeniden
iletilmesi zamanını yenilemez. Yüz kaybı desteği kendini beslemez ve süresi dolar.
Yeni koşul X, mevcut koşulun yokluğu Y saniye beklenerek onaylanır. Uyanıktan
giriş X, uyanığa dönüş Y, diğer geçişler `max(X,Y)` bekler. `Decision.baslangic_s`
onaylanan durumun başlangıcıdır. Uyarı ve JSON, Sena'nın modüllerinden geçer;
yanlış alarm hesabı yorgun kareleri değil gerçek yeni uyarıları sayar.

## G5 seçimi ve veri sınırları

Göz eşikleri yalnızca Fold1–Fold2 üzerinde karşılaştırılır. Seçilen tek aday
Fold3'te kontrol edilir; Fold3 sonuçlarıyla yeniden seçim yapılmaz. Deneme
değerleri, ölçülen tablo ve gerekçe [G5 belgesinde](../goz/G5.md) yer alır.
Baş, ağız, karar ve uyarı için ekipte seçilmiş ayarlar aynı değerlendirme hattında
kullanılır. Fold3 kişi 32/sınıf 10 parquetinin 603,8 saniyelik zaman kapsamı,
etiketteki 421,0 + 182,8 saniyelik iki kaynak parçayla eşleşir.

G5 seçimi: kapanma 1,0 s, PERCLOS 0,15. Fold1–Fold2 yakalama %62,5;
Fold3 kontrol yakalama %41,67. Her iki grupta %80 hedefine ulaşılamadı.

## G6 final test protokolü

Göz, ağız, baş ve belirsiz ayar PR'ları main'e girdikten sonra:

1. Güncel main ve temiz çalışma dizini doğrulanır; seçilmiş config özeti sabitlenir.
2. Bu commit'e `v0.1` etiketi konur ve GitHub'a gönderilir.
3. İlk Fold4 okumasından önce kalıcı, atomik başlatma kaydı yazılır.
4. Fold4 tek kez çalıştırılır; hata olsa da kayıt silinip yeniden başlanmaz.
5. Sonuçlar raporlanır; bundan sonra eşikler değiştirilmez.

Ön koşul denetimi `python scripts/g6_final.py` ile, gerçek final çalışması
koşullar sağlandığında `python scripts/g6_final.py --calistir` ile yapılır.
Ön koşul denetimi Fold4'ü açmaz. `--cikti` değişikliği tek çalıştırma kaydını aşmaz.

## Final sonuç tablosu — Fold4

Final koşusu 4 Aralık 2026'da, ayar dallarının main içinde olduğu doğrulandıktan
sonra yapıldı. **12 katılımcı / 36 video tamamlandı; atlanan video yok.** İlk 60
saniyelik kişisel kalibrasyon ölçümden çıkarıldı ve kişinin 5/10 videolarına
aktarıldı. Aynı değerlendirme hattı kaynak zamanlarıyla 15 kare/sn çalıştı.

| Ölçüt | Hedef | Ölçülen | Sonuç |
|---|---|---|---|
| Yanlış alarm (10 dk başına) | ≤ 1 | 0.1788 | ulaşıldı |
| Uykulu video yakalama | ≥ %80 | %66.67 | ulaşılamadı |
| Kişi içi ayrım (10 > 0 yorgun süre) | ≥ %80 | %66.67 | ulaşılamadı |
| Kişi içi sıralama (0 < 5 < 10) | raporlanır | %25.00 | raporlandı |
| Belirsiz oranı | raporlanır | %0.00 | raporlandı |

Uykulu videoların **8/12'si** yakalandı; kişi içi ayrım **8/12**, sıralama
**3/12** kişide sağlandı. Yanlış alarm hedefine ulaşıldı; %80 yakalama ve %80
kişi içi ayrım hedeflerine ulaşılamadı. Başarısız hedefler gizlenmedi; final
sonucunu iyileştirmek için yeniden eşik seçilmedi veya Fold4 tekrar çalıştırılmadı.

### Dondurma ve tek koşu kanıtı

- Etiket: [v0.1](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/tree/v0.1).
- Dondurulan main commit'i: `51bdbde656d5701a3f732ae769173d249291004a`.
- Başlatma zamanı (Türkiye): 04.12.2026 16:19:43.
- Komut: `python scripts/g6_final.py --calistir`; başarılı çıkış kodu 0.
- Önceden final kaydı veya v0.1 etiketi olmadığı kontrol edildi. Etiket GitHub'a
  gönderildikten sonra ilk Fold4 okumasından önce atomik başlatma kaydı yazıldı.
- Başlatma kaydı `tamamlandi` durumunda; standart çalıştırıcı günlüğünde de tek
  test koşusu var. Final testi farklı çıktı klasörüyle veya aynı etiketle yeniden
  başlatmaya yönelik korumalar mevcuttur.
- Drive'dan alınan 36 dosyanın bayt boyutları ve MD5 özetleri doğrulandı.
  Parquet şemaları, kişi/sınıf kapsamı ve etiket süreleri ölçümde denetlendi.
- Dondurulmuş ayarların özeti: `f6259ce79ea2da026a7021fd8c2581bfb6ff715d5fbcba06a87c230786fd27a7`.
- `git diff v0.1 -- config.toml` boş; test sonrası hiçbir eşik değişmedi.

Sayısal sonuç ve kanıt özeti [G6-sonuclar.json](../goz/G6-sonuclar.json) içindedir.
Ayrıntılı dosya manifesti ve tek başlatma kaydı yerelde
`data/reports/G6/final_test_kaydi.json`, indirme kontrolü
`data/reports/G6/drive_indirme_dogrulama.json`, ortak koşu günlüğü
`cikti/calistirmalar.log` içindedir. Gerçek parquetler veya ham videolar Git'e eklenmez.

### Canlı hız ve gecikme hedeflerinin kapsamı

| Hedef | Mevcut kanıt | Değerlendirme |
|---|---|---|
| Webcam ≥15 kare/sn | Casım'ın video tabanlı hız ölçümü: 24,7 kare/sn | Video deneyinde ulaşıldı; fiziksel webcam için ayrı ölçüm gerekli |
| Canlı uyarı gecikmesi ≤2 s | Casım'ın otomatik 10 Hz senaryosu: en çok 1,5 s | Otomatik senaryoda ulaşıldı; fiziksel webcam için ayrı ölçüm gerekli |

Bu iki sayı Fold4 final koşusundan ölçülmedi. Kaynak
[baş teknik notu](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/blob/40008bd1262b4006d03816c89d76816aa9ef381f/docs/teknik-not/bas.md)
fiziksel webcam tekrarının ayrıca yapılacağını belirtir. Video ve sentetik
senaryo sonuçları fiziksel webcam doğrulaması olarak sunulmaz; canlı demo
Casım'ın G6 görevidir. Buradaki Fold4 başarı sonuçları gerçek final ölçümüdür.
