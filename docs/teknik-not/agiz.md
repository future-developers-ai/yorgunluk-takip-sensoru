# Ağız Ölçümü, Esneme İşareti, Uyarı ve JSON Panel Çıktısı

Operatörün ağız açıklığını izleyerek esnemeyi konuşmadan ayırır, tekrarlanan
esnemelerden `sik_esneme` (zayıf) işaretini üretir, karar modülünün çıktısını
iki seviyeli uyarıya dönüştürür ve operatör paneline JSON Lines formatında
iletir.

## Esneme tanımı ve ağız ölçümü (`features/mouth.py`)

`AgizOlcer`, MediaPipe Face Landmarker'ın `jawOpen` blendshape skorunu (`0`
kapalı, `1` tam açık) zaman sırasıyla işler:

- **Esneme ile konuşma ayrımı:** Konuşmada ağız kısa sürelerle açılıp kapanır.
  Bir hareketin esneme sayılabilmesi için `jawOpen > jaw_esik` koşulunun
  **kesintisiz** olarak en az `min_sure_s` saniye sürmesi gerekir. Ağız
  kapalıya dönmeden aynı esneme olayı birden fazla sayılmaz.
- **Kayan pencere:** Son `pencere_dk` dakika içinde tamamlanan esnemelerin
  zaman damgaları saklanır; pencere dışına düşen eski esnemeler otomatik olarak
  silinir ve `Features.esneme_sayisi` alanı güncel sayacı taşır.
- **Yüz kaybı:** `yuz_var=False` veya geçersiz `jawOpen` durumunda açık kalma
  sayacı sıfırlanır ve `None` döndürülür.

## Esneme işareti (`rules/esneme_isareti.py`)

`esneme_isareti()` karar vermez; yalnızca karar birleştiricisine gidecek zayıf
işareti üretir:

- Son `pencere_dk` içinde en az `sik_esneme_esik` (2) esneme varsa
  `Isaret(ad="sik_esneme", guc="zayif", t_s=..., neden="esneme_<sayi>_<N>dk")`
  döndürülür (örnek: `esneme_2_3dk`).
- Tek esnemede, konuşmada, yüz görünmediğinde (`yuz_var=False`) veya görüntü
  karanlık olduğunda (`parlaklik < parlaklik_esik`) işaret üretilmez (`None`).
- Kodda sabit eşik sayısı yoktur; tüm parametreler `config.toml` içindeki
  `[mouth]` ve `[visibility]` bölümlerinden `yorgunluk/config.py` ile okunur.

### G5 ayar özeti (`config.toml`)

Eşikler **Fold1 + Fold2 (72 video)** üzerinde ayarlanıp **Fold3 (36 video)**
üzerinde tek seferde doğrulanmıştır (Fold4 açılmamıştır):

| Bölüm / Parametre | Seçilen değer | Açıklama |
|---|---:|---|
| `[mouth].jaw_esik` | `0.5` | Esneme için ağız açıklığı eşiği (`0–1`) |
| `[mouth].min_sure_s` | `1.0` sn | Kesintisiz açık kalma süresi (konuşma filtresi) |
| `[mouth].pencere_dk` | `3.0` dk | Esneme sayım penceresi ($N$) |
| `[mouth].sik_esneme_esik` | `2` | `sik_esneme` işareti için minimum esneme sayısı |
| `[karar].giris_s` ($X$) | `1.5` sn | Yeni durumun onaylanması için histerezis giriş süresi |
| `[karar].cikis_s` ($Y$) | `3.0` sn | Mevcut durumdan çıkış için histerezis süresi |
| `[uyari].bekleme_s` | `30.0` sn | Aynı seviyedeki uyarının tekrar etmeme süresi |
| `[uyari].json_periyot_s` | `1.0` sn | Panel JSON satırı yazım periyodu |

- **Fold1 + Fold2 (72 video):** Uyanık videolarda `0/24` yanlış `sik_esneme`;
  `giris_s=1.5, cikis_s=3.0` ile belirsiz oranı `%0.4 → %0.2` seviyesine indi,
  yanlış alarm `0.05 / 10 dk` oldu.
- **Fold3 (36 video, kontrol):** Yanlış alarm **`0.25 / 10 dk`** (hedef
  `≤ 1.0`), uyanık videolarda `0/12` yanlış `sik_esneme`, uykulu videolarda
  `5/12` gerçek sık esneme yakalandı.

## Uyarı seviyeleri (`app/alert.py`)

`UyariYoneticisi` (canlı akış) ve `uyarilari_uret()` (ekrandan bağımsız toplu
ölçüm) `Decision` nesnelerini iki seviyeli uyarıya dönüştürür:

| Karar durumu | Uyarı seviyesi | Ekranda yazı | Kısa ses |
|---|---|---|---|
| `uyanik` | `yok` | Hayır | Hayır |
| `belirsiz` | `yok` | Hayır | Hayır |
| `hafif_uykulu` | `yazi` | Evet | Hayır |
| `yorgun` | `ses` | Evet | Evet |

- Aynı seviyedeki uyarı `[uyari].bekleme_s` (`30.0` sn) dolmadan tekrar
  üretilmez; böylece sürekli yorgunlukta operatör tekrarlayan alarmlarla
  bunaltılmaz.
- Daha yüksek seviyeye geçişte (`hafif_uykulu → yorgun`) yeni seviyenin uyarısı
  bekleme süresine takılmadan anında üretilir.

## Operatör paneli JSON alanları (`app/output.py`, `docs/panel-arayuzu.md`)

`PanelCiktisi`, her durum değişiminde, yeni uyarı üretildiğinde ve saniyede bir
(`json_periyot_s = 1.0`) tek satır UTF-8 JSON (JSON Lines) üretir:

| Alan | Tip | Anlam |
|---|---|---|
| `t_s` | `float` | Oturum veya video başlangıcından geçen süre (saniye) |
| `durum` | `str` | `uyanik`, `hafif_uykulu`, `yorgun` veya `belirsiz` |
| `neden` | `str` | Etkin gerekçe (yoksa `""`; birden fazlaysa `;` ile ayrılır) |
| `uyari` | `bool` | Bu kayıtta operatöre yeni uyarı üretildiyse `true`, değilse `false` |

Örnek satır:

```json
{"t_s": 12.4, "durum": "yorgun", "neden": "goz_kapali_1.6s", "uyari": true}
```

## Sınırlar

- Operatör esnerken elini ağzının önüne koyarsa yüz noktaları kapanabilir veya
  `jawOpen` skoru düşebilir; bu durumda esneme kaçırılabilir.
- `sik_esneme` tek başına zayıf işarettir (`hafif_uykulu` üretir); `yorgun`
  kararı için başka bir zayıf işaret (ör. `perclos_yuksek`) veya güçlü bir
  işaret (`uzun_kapanma`, `bas_dusmesi`) gerekir.
