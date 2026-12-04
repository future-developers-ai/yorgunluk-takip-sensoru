# Operatör Yorgunluk ve Dikkat Analizi — Teknik Prototip

Sistem, webcam görüntüsünden operatörün durumunu dört sınıftan birine ayırır: `uyanik`, `hafif_uykulu`, `yorgun`, `belirsiz`.

MediaPipe Face Landmarker yüzü bulur ve her kare için 478 yüz noktası, 52 blendshape skoru ve başın 4×4 dönüş matrisini verir. Ekip bu çıktılardan özellik hesaplar ve **kural tabanlı** karar verir. Sistem model eğitmez.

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
  Finalden sonra hiçbir eşik değiştirilmedi. Aşağıdaki takvim ve hedeflenen yapı
  tamamlanmış işlerin listesi olarak okunmamalıdır.

## Karar mantığı

Özellik modülleri yorgunluk hakkında karar vermez. Kurallar işaret (`Isaret`) üretir.

| İşaret | Güç | Tanım |
|---|---|---|
| `uzun_kapanma` | Güçlü | Göz eşik süreden uzun kesintisiz kapalı kalır |
| `perclos_yuksek` | Zayıf | Son pencerede PERCLOS eşik değeri aşar |
| `sik_esneme` | Zayıf | Yapılandırılan zaman penceresindeki esneme sayısı eşiğe ulaşır |
| `bas_dusmesi` | Güçlü | Baş hızla öne eğilir ve aynı anda gözler kapanır |

`yorgun` kararı yalnızca birleştirme modülünde verilir: son pencerede en az bir güçlü işaret ya da en az iki farklı zayıf işaret gerekir.

Karar sırası:

1. Yorgunluk kuralı sağlanıyorsa durum `yorgun` olur.
2. Yüz kaybolmuşsa ve kaybolmadan hemen önce bir yorgunluk işareti ya da baş düşmesi görülmüşse durum `yorgun` olarak kalır.
3. Yüz görünmüyorsa, görüntü karanlıksa ya da baş aşırı dönükse durum `belirsiz` olur.
4. En az bir zayıf işaret varsa durum `hafif_uykulu` olur.
5. Hiçbiri sağlanmıyorsa durum `uyanik` olur.

Uygulanan göz, görünürlük ve karar eşikleri `config.toml` dosyasından okunur.
Durum geçişleri yapılandırılan giriş/çıkış bekleme sürelerinden sonra onaylanır.
Diğer ekip modülleri birleştirilirken ilgili ayar bölümleri de bütünleştirilir.

## Veri

Veri seti [UTA-RLDD](https://sites.google.com/view/utarldd/home)'dir. Etiketler video başınadır: 0 (uyanık), 5 (hafif uykulu), 10 (uykulu).

| Fold | Kullanım |
|---|---|
| Fold1, Fold2 | Eşik ayarı |
| Fold3 | Doğrulama |
| Fold4 | Test (6. güne kadar sonuçlarına bakılmaz) |
| Fold5 | Yedek |

**Video, yüz görüntüsü, işlenmiş veri ve kişi adı repoya girmez. Repo herkese açıktır.**

## Ölçütler

| Ölçüt | Hedef |
|---|---|
| Uyanık (0) videolarında 10 dakikadaki `yorgun` uyarısı | En fazla 1 |
| En az bir `yorgun` uyarısı çıkan uykulu (10) video oranı | En az %80 |
| Uykulu videosunda uyanık videosundan uzun `yorgun` süresi olan kişi oranı | En az %80 |
| Canlı webcam işlem hızı | En az 15 kare/sn |
| Uyarı gecikmesi (webcam demosu) | En fazla 2 saniye |

Hafif uykulu (5) videolar ayrı raporlanır. Veri etiketleri video başınadır;
kare bazındaki `hafif_uykulu` ve `belirsiz` geçişleri için ayrıca sentetik testler
ve webcam demosu kullanılır. `belirsiz` durumunun ayrı veri etiketi yoktur.

## Roller

| Sinyal | Sistem parçası |
|---|---|
| Göz | Birleştirme ve histerezis |
| Ağız | Uyarı ve JSON çıktısı |
| Baş | Canlı döngü ve kaynak okuma |
| Yüz görünürlüğü | Toplu çalıştırıcı ve ölçüm |

Review döngüsü: Göz → Ağız'ın, Ağız → Baş'ın, Baş → Yüz görünürlüğü'nün, Yüz görünürlüğü → Göz'ün PR'larını inceler.

## Takvim (7 gün)

| Gün | İş | Günün sonunda |
|---|---|---|
| G1 | Altyapı ve veri | Sözleşme dondu, MediaPipe modülü çalışıyor, CI kuruldu, veri iniyor |
| G2 | Özellik ve veri işleme | Dört özellik modülü testli, dört fold işlendi, bölme sabit |
| G3 | Kural ve test | İşaret ve oy kuralları testli |
| G4 | Sistem ve test | Webcam'de canlı durum, uyarı ve JSON, tek komutla ölçüm |
| G5 | Eşik ayarı | Eşikler seçildi ve doğrulama grubunda kontrol edildi |
| G6 | Test, demo ve README | Eşikler donduruldu, test grubu bir kez çalıştırıldı, demo yapıldı |
| G7 | Kapanış ve tampon | Teknik not birleştirildi, geciken işler kapandı |

## Hedeflenen yapı

```
contracts.py        ortak veri tipleri
config.toml         bütün eşikler
yorgunluk/          ayar yükleyici
capture/            kare okuma ve MediaPipe
features/           göz, ağız, baş, görünürlük
rules/              işaretler, oylar, birleştirme
app/                canlı döngü, uyarı, JSON
scripts/            model indirme, çıkarım, toplu çalıştırma
eval/               ölçüm
tests/              birim ve uçtan uca testler
labels/             etiket dosyaları
docs/               veri notu, panel arayüzü, teknik not
data/               yerel veri (repoya girmez)
```

## Kurulum ve test

GitHub CI Python 3.12 kullanır. Birim testleri kamera gerektirmez; canlı kullanım için webcam gerekir.

```bash
git clone https://github.com/future-developers-ai/yorgunluk-takip-sensoru.git
cd yorgunluk-takip-sensoru
git switch goz
python -m venv .venv
# Ortamı etkinleştir: Windows PowerShell'de .\.venv\Scripts\Activate.ps1
# Linux/macOS'ta: source .venv/bin/activate
python -m pip install -e ".[dev]"
python scripts/get_model.py
python -m pytest -q
```

Branch ve review kuralları: [BRANCH-KURALLARI.txt](BRANCH-KURALLARI.txt)
