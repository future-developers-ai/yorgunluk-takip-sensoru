# Operatör Paneli Arayüzü (JSON Lines)

Sistem, operatör durumunu ve uyarı olaylarını **UTF-8 JSON Lines** (her satırda bir JSON nesnesi) biçiminde operatör paneline iletir.

## Yazım Sıklığı

Bir JSON satırı şu durumlarda üretilir:
- İlk karar alındığında,
- Operatör durumu (`durum`) değiştiğinde,
- Bekleme süresi dışında yeni bir uyarı tetiklendiğinde,
- Son yazımdan itibaren `config.toml` içindeki `[uyari].json_periyot_s` (varsayılan `1.0` saniye) geçtiğinde.

## Alanlar

| Alan | Tip | Açıklama |
|---|---|---|
| `t_s` | Sayı (`float`) | Oturum veya video başlangıcından itibaren geçen süre (saniye). |
| `durum` | Metin (`str`) | Operatör durumu: `uyanik`, `hafif_uykulu`, `yorgun` veya `belirsiz`. |
| `neden` | Metin (`str`) | Duruma yol açan işaret veya gerekçe (yoksa `""`; birden fazlaysa `;` ile ayrılır). |
| `uyari` | Boolean (`bool`) | Bu satırda operatöre yeni bir uyarı verildiyse `true`, aksi halde `false`. |

## Uyarı Seviyeleri ve Bekleme Süresi

- `hafif_uykulu`: Ekranda yazı uyarısı (`seviye="yazi"`, ses çalmaz).
- `yorgun`: Ekranda yazı ve ses uyarısı (`seviye="ses"`). Canlı sistemde ses nabız gibi tekrarlar (`app/ses.py`, `config.toml` `[ses]`); baş eğimi eşiği aşılınca da çalar, JSON kaydı değişmez.
- `uyanik` ve `belirsiz`: Uyarı üretilmez.
- Aynı seviyedeki uyarı, `[uyari].bekleme_s` (başlangıç değeri `10.0` sn) dolmadan tekrar üretilmez.

## Örnek Çıktı

```json
{"t_s": 0.0, "durum": "uyanik", "neden": "", "uyari": false}
{"t_s": 1.0, "durum": "uyanik", "neden": "", "uyari": false}
{"t_s": 12.4, "durum": "hafif_uykulu", "neden": "esneme_2_3dk", "uyari": true}
{"t_s": 15.0, "durum": "yorgun", "neden": "goz_kapali_1.6s", "uyari": true}
{"t_s": 16.0, "durum": "yorgun", "neden": "goz_kapali_1.6s", "uyari": false}
```
