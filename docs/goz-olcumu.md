# G2 — Göz ölçümü

Görev: https://app.clickup.com/t/z8rzdgcbag

`features/eye.py`, mevcut `contracts.FaceObs` girdisini alır ve yalnızca göz
alanları doldurulmuş `contracts.Features` döndürür. İşaret ve karar üretmez.
Diğer modüllerin ölçümleri bu nesneye sonradan birleştirilir.

## Canlı kullanım

```python
from features.eye import GozOlcer

olcer = GozOlcer(mod="canli")
# Her karede, aynı ölçerle:
olcum = olcer.obs_guncelle(obs)  # Casım'ın YuzAnalizci çıktısı
```

İlk 30 saniyede iki göz skorunun ortalaması toplanır; açık göz referansı bu
skorların medyanıdır. Medyan tekil göz kırpmalarının etkisini azaltır.
Operatör kalibrasyonda kameraya açık gözle bakmalıdır. Kapalı eşiği:

`acik_goz_skor + kapali_esik_orani * (1 - acik_goz_skor)`

Bu formül G2 için açıkça seçilmiş başlangıç yöntemidir; ClickUp belirli bir
formül vermemektedir. Oran `config.toml` içindeki `[eye]` bölümünden okunur;
gerçek veride seçilmiş veya başarı hedefleriyle doğrulanmış bir eşik değildir.

Kalibrasyon [ilk zaman, ilk zaman + süre) aralığıdır. Bu aralıktaki kareler
PERCLOS'a ve kapanma sayacına girmez. Kalibrasyonda skor dolu, diğer iki göz
ölçümü None'dır. Sınır anındaki kare ilk ölçüm karesidir.

## Veri seti

Her kişinin sınıf 0 videosunda `GozOlcer(mod="veri_seti")` kullanılır. İlk 60
saniye kalibrasyondur ve değerlendirmeden çıkarılır. Kalibrasyon tamamlanınca
`olcer.acik_goz_skor` saklanır. Aynı kişinin 5 ve 10 videolarında yeni ölçer
`GozOlcer(acik_goz_skor=referans)` ile kurulur; bu videolarda yeniden
kalibrasyon yapılmaz. Farklı kişiler arasında referans paylaşılmaz.

Parquet satırları için `guncelle(t_s, yuz_var, eyeBlinkLeft, eyeBlinkRight,
parlaklik)` kullanılabilir. Skorlar hem açık FaceObs alanlarından hem de
`blendshapes` sözlüğünden okunabilir. Her yeni video için sayaçlar sıfırlanır.
Gerçek veride geliştirme ve ayar yalnızca Fold1 ve Fold2 ile yapılır.

## Eksik veri ve zaman

- Yüz yoksa veya iki skordan biri eksik/geçersizse sonuç None olur.
- Böyle bir kare PERCLOS paydasına girmez ve kesintisiz kapanmayı sıfırlar.
- PERCLOS, `(t-60, t]` içindeki geçerli ölçüm karelerinde kapalı kare oranıdır;
  60 saniye dolmadan eldeki karelerle hesaplanır. Bu, ClickUp'taki kare oranıdır;
  değişken FPS'te süreyle ağırlıklandırılmış oranla aynı olmayabilir.
- Skor kapalı eşiğini aşınca kapanma başlar. Süre kare sayısından değil,
  kaynak zaman damgalarının farkından hesaplanır. İlk kapalı karede süre 0'dır.
- Zaman sonlu, negatif olmayan ve kesin artan olmalıdır.
- Kalibrasyonda hiç geçerli skor bulunmazsa veya medyan 1 ise anlaşılır hata
  verilir; açık gözle yeni oturum başlatılmalıdır.
- Karanlık kontrolü G3 işaret modülündedir. G2 ölçümü parlaklığı yalnızca taşır.

## Doğrulama

`python -m pytest tests/test_eye.py -q`

Testler gerçek video kullanmaz. Mevcut uzun göz kapanması sahte dizisinde
1,6 saniyelik kapanma, 0,1 saniye toleransla kontrol edilir. Ayrıca canlı/veri
kalibrasyonu, referans taşıma, pencere kayması, eksik yüz/skor ve zaman
kontrolleri vardır. Bu testler gerçek Fold1 çıkarımı veya G5 eşik ayarı yerine
geçmez. G3 `rules/goz_isaretleri.py` ve `tests/test_goz.py` ayrı görevlerdir.

1 Aralık 2026, G4 dahil `4be1cca` üzerindeki son yerel kontrol (D:\yorgunluk-takip-sensoru, Python 3.11, Windows):

- Göz ölçümü: 27 test geçti.
- G2 göz ölçümü + G3 göz işaretleri: 65 test geçti. G4 karar testleri: 63 test geçti.
- Bütün repo: 198 test geçti, ffmpeg bulunmadığı için mevcut dönüştürme/yön testi atlandı.
- GitHub CI ile aynı E4/E7/E9/F seçimi ve mevcut F401 istisnalarıyla ruff geçti.
- Fold1 kişi 10'un sınıf 0 videosunda gerçek parquet entegrasyonu denendi:
  16.309 kare okundu, ilk 60 saniye kalibrasyona ayrıldı ve 14.507 karede göz
  ölçümü üretildi. Yüz kaybı veya göz ölçümü çalışma hatası olmadı.
- Bu gerçek video kontrolü G5 eşik ayarı veya yorgunluk başarısı ölçümü değildir.

Komutlar proje kökünden çalıştırılır:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

[4be1cca için GitHub CI](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/actions/runs/46733137154)
başarıyla tamamlandı. Kod `goz` dalında ve
[PR #20](https://github.com/future-developers-ai/yorgunluk-takip-sensoru/pull/20)
ile main’e birleştirilmiştir (`51bdbde`).
G3 işaretleri ve G4 karar/histerezis uygulanmıştır. [G5 göz eşik seçimi](goz/G5.md)
Fold1–Fold2 ile yapılmış ve seçilen değerler Fold3’te kontrol edilmiştir; %80 yakalama
hedefine ulaşılamamıştır. [G6 final ölçümü](goz/G6.md), v0.1 ile dondurulan main üzerinde Fold4’te tek kez
tamamlanmıştır; eşikler finalden sonra değiştirilmemiştir.

Fold1 çıkarımının toplu teslim raporu data/reports/Fold1/ altında tutulur;
gerçek veri ve önizlemeler Git'e girmez. Ortak klasör tesliminin durumu
[Fold1 veri notunda](veri/Fold1.md) izlenir.
