# Göz ölçümü, işaretler ve karar kuralı

Görev: [G6 Işıl — Final test ölçümü ve göz notu](https://app.clickup.com/t/z8rzdgcbaq).

**Durum: teknik açıklama hazır; G6 final testi henüz çalıştırılmadı.** Ayar
PR'ları main'e birleşmeden eşikler dondurulmaz ve v0.1 etiketi oluşturulmaz.
Bu belge Fold4 sonucu veya projenin hedeflere ulaştığı iddiası değildir.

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

## Final sonuç tablosu — henüz ölçülmedi

| Ölçüt | Hedef | Ölçülen | Sonuç |
|---|---|---|---|
| Uyanık videolarda yorgun uyarısı / 10 dakika | ≤ 1 | bekleniyor | ölçülmedi |
| Uykulu video yakalama | ≥ %80 | bekleniyor | ölçülmedi |
| Kişi içi ayrım | ≥ %80 | bekleniyor | ölçülmedi |
| Kişi içi sıralama | raporlanır | bekleniyor | ölçülmedi |
| Belirsiz oranı | raporlanır | bekleniyor | ölçülmedi |
| Canlı sistem hızı | ≥ 15 kare/sn | bekleniyor | canlı ölçüm gerekli |
| Canlı uyarı gecikmesi | ≤ 2 saniye | bekleniyor | canlı ölçüm gerekli |

Fold4 dosyası bu hazırlık sırasında açılmamıştır. Final tamamlanınca tablo,
ölçülen değer ve `ulaşıldı/ulaşılamadı` ile doldurulur. Webcam hızı ve gecikmesi
parquet üzerinden türetilemez; gerçek donanım/demo kanıtı ayrıca belirtilir.
