"""Canlı pencerede göz, ağız ve baş ölçümlerinin çizimi.

Bu modül yalnızca görüntünün üstüne çizer; karar vermez ve ölçüm yapmaz.
Çizim kuralları:

* Yüz noktaları: her üçüncü nokta, küçük gri daire.
* Gözler: açıkken yeşil, kapalıyken (skor > kapalı eşik) kırmızı çokgen.
* Ağız: kapalıyken mavi, `jawOpen` eşiğin üstündeyken turuncu çokgen.
* Üstte siyah bilgi bandı, solunda durum rengiyle şerit; dört satır:
  durum ve neden, göz, ağız, baş. Yüz yoksa ilgili satır "olculemedi" yazar.
* Yeni uyarı çıktıysa sağ üstte 3 saniye "UYARI".
* Nabız sesi çalarken görüntünün çevresinde kırmızı çerçeve ve bandın sağında
  "YORGUN" yazısı (ses: göz >= 1,5 sn kapalı ya da baş düşmesi/eğimi, bkz. app/ses.py).

Metinler ASCII'dir: OpenCV'nin Hershey yazı tipi Türkçe harf çizemez.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from contracts import FaceObs

# MediaPipe Face Landmarker 478 noktalı ağ içindeki göz ve dudak halkaları.
SOL_GOZ = [33, 160, 158, 133, 153, 144]
SAG_GOZ = [362, 385, 387, 263, 373, 380]
AGIZ = [61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91]

# BGR renkler.
DURUM_RENGI = {
    "uyanik": (80, 200, 80),
    "hafif_uykulu": (0, 200, 255),
    "yorgun": (60, 60, 240),
    "belirsiz": (170, 170, 170),
}
GOZ_ACIK = (80, 220, 80)
GOZ_KAPALI = (60, 60, 240)
AGIZ_KAPALI = (230, 160, 60)
AGIZ_ACIK = (0, 140, 255)
NOKTA = (200, 200, 200)
SES_RENGI = (60, 60, 240)
CERCEVE_KALINLIGI = 8

BAND_YUKSEKLIGI = 128
UYARI_SURESI_S = 3.0


@dataclass(frozen=True)
class CizimBilgisi:
    """Bir kare için ekranda gösterilecek ölçümler; hepsi isteğe bağlıdır."""

    t_s: float
    durum: str
    neden: str = ""
    kalan_kalibrasyon_s: float = 0.0
    goz_skor: float | None = None
    goz_esik: float | None = None  # None: göz kalibrasyonu sürüyor
    perclos: float | None = None
    kapali_sure_s: float | None = None
    jaw_open: float | None = None
    jaw_esik: float = 0.5
    esneme_sayisi: int | None = None
    parlaklik: float | None = None
    yaw_deg: float | None = None
    pitch_deg: float | None = None
    roll_deg: float | None = None
    pitch_hizi_deg_s: float | None = None
    bas_kalibre_mi: bool = False
    son_uyari_t_s: float | None = None  # son yeni uyarının zamanı
    ses_aktif: bool = False  # nabız sesi şu an çalıyor mu (app/ses.py)


def _yaz(img: np.ndarray, metin: str, y: int, renk: tuple[int, int, int] = (255, 255, 255)) -> None:
    """Okunaklı olması için siyah dış çizgili yazı."""
    yazi = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(img, metin, (16, y), yazi, 0.62, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, metin, (16, y), yazi, 0.62, renk, 1, cv2.LINE_AA)


def _yuz_cizgileri(img: np.ndarray, obs: FaceObs, b: CizimBilgisi) -> None:
    if not obs.yuz_var or obs.landmarks is None:
        return
    yuk, gen = img.shape[:2]
    noktalar = (obs.landmarks[:, :2] * (gen, yuk)).astype(int)
    for x, y in noktalar[::3]:
        cv2.circle(img, (int(x), int(y)), 1, NOKTA, -1)

    kapali = (
        b.goz_skor is not None and b.goz_esik is not None and b.goz_skor > b.goz_esik
    )
    for halka in (SOL_GOZ, SAG_GOZ):
        cv2.polylines(
            img,
            [noktalar[halka].reshape(-1, 1, 2)],
            True,
            GOZ_KAPALI if kapali else GOZ_ACIK,
            2,
            cv2.LINE_AA,
        )
    acik = b.jaw_open is not None and b.jaw_open > b.jaw_esik
    cv2.polylines(
        img,
        [noktalar[AGIZ].reshape(-1, 1, 2)],
        True,
        AGIZ_ACIK if acik else AGIZ_KAPALI,
        2,
        cv2.LINE_AA,
    )


def _bilgi_bandi(img: np.ndarray, b: CizimBilgisi) -> None:
    gen = img.shape[1]
    renk = DURUM_RENGI.get(b.durum, (255, 255, 255))
    cv2.rectangle(img, (0, 0), (gen, BAND_YUKSEKLIGI), (0, 0, 0), -1)
    cv2.rectangle(img, (0, 0), (10, BAND_YUKSEKLIGI), renk, -1)

    kalibrasyon = f"   [KALIBRASYON: kalan {b.kalan_kalibrasyon_s:.0f}s, kameraya bakin]" if (
        b.kalan_kalibrasyon_s > 0
    ) else ""
    _yaz(img, f"DURUM: {b.durum}   t={b.t_s:5.1f}s   {b.neden[:48]}{kalibrasyon}", 24, renk)

    if b.goz_skor is None:
        _yaz(img, "goz: olculemedi (yuz yok)", 50)
    elif b.goz_esik is None or b.perclos is None:
        _yaz(img, f"goz skoru {b.goz_skor:.2f}  (kalibrasyon...)", 50)
    else:
        _yaz(
            img,
            f"goz skoru {b.goz_skor:.2f}  esik {b.goz_esik:.2f}  "
            f"PERCLOS {b.perclos:.2f}  kapali {b.kapali_sure_s or 0.0:.1f}s",
            50,
        )

    jaw = f"{b.jaw_open:.2f}" if b.jaw_open is not None else "yok"
    esneme = b.esneme_sayisi if b.esneme_sayisi is not None else 0
    parlaklik = f"{b.parlaklik:.0f}" if b.parlaklik is not None else "yok"
    _yaz(img, f"jawOpen {jaw}   esneme {esneme}   parlaklik {parlaklik}", 76)

    if b.yaw_deg is None or b.pitch_deg is None or b.roll_deg is None:
        _yaz(img, "bas: olculemedi (yuz yok)", 102)
    else:
        hiz = f"  hiz {b.pitch_hizi_deg_s:+.0f}d/s" if b.pitch_hizi_deg_s is not None else ""
        evre = "(kalibre)" if b.bas_kalibre_mi else "(kalibrasyon)"
        _yaz(
            img,
            f"bas  yaw {b.yaw_deg:+.0f}  pitch {b.pitch_deg:+.0f}  roll {b.roll_deg:+.0f}{hiz}  {evre}",
            102,
        )

    if b.son_uyari_t_s is not None and b.t_s - b.son_uyari_t_s < UYARI_SURESI_S:
        konum = (gen - 190, 60)
        yazi = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(img, "UYARI", konum, yazi, 1.4, (0, 0, 0), 6)
        cv2.putText(img, "UYARI", konum, yazi, 1.4, (0, 215, 255), 3)

    if b.ses_aktif:
        yazi = cv2.FONT_HERSHEY_SIMPLEX
        konum = (gen - 190, 110)
        cv2.putText(img, "YORGUN", konum, yazi, 0.9, (0, 0, 0), 5)
        cv2.putText(img, "YORGUN", konum, yazi, 0.9, SES_RENGI, 2)


def _ses_cercevesi(img: np.ndarray, b: CizimBilgisi) -> None:
    if not b.ses_aktif:
        return
    yuk, gen = img.shape[:2]
    cv2.rectangle(
        img,
        (0, 0),
        (gen - 1, yuk - 1),
        SES_RENGI,
        CERCEVE_KALINLIGI,
    )


def isaretle(goruntu: np.ndarray, obs: FaceObs, bilgi: CizimBilgisi) -> None:
    """`goruntu` (BGR, uint8) üzerine yüz çizgilerini ve bilgi bandını yerinde çizer."""
    _yuz_cizgileri(goruntu, obs, bilgi)
    _bilgi_bandi(goruntu, bilgi)
    _ses_cercevesi(goruntu, bilgi)
