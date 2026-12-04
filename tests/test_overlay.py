"""app/overlay.py çizim kuralları: renkler, bilgi bandı ve yüz yokken davranış."""

import numpy as np

from app.overlay import (
    AGIZ,
    AGIZ_ACIK,
    AGIZ_KAPALI,
    BAND_YUKSEKLIGI,
    DURUM_RENGI,
    GOZ_ACIK,
    GOZ_KAPALI,
    SAG_GOZ,
    SOL_GOZ,
    CizimBilgisi,
    isaretle,
)
from contracts import FaceObs

YUKSEKLIK, GENISLIK = 480, 640


def _bos_kare() -> np.ndarray:
    return np.full((YUKSEKLIK, GENISLIK, 3), 127, dtype=np.uint8)


def _halka(nokta_sayisi: int, cx: float, cy: float, r: float) -> np.ndarray:
    aci = np.linspace(0, 2 * np.pi, nokta_sayisi, endpoint=False)
    return np.stack([cx + r * np.cos(aci), cy + r * np.sin(aci), np.zeros(nokta_sayisi)], axis=1)


def _yuz() -> FaceObs:
    """Göz ve ağız halkaları bilinen yerlerde, bilgi bandının altında olan sahte yüz."""
    nokta = np.tile([0.5, 0.5, 0.0], (478, 1))
    nokta[SOL_GOZ] = _halka(len(SOL_GOZ), 0.3, 0.6, 0.06)
    nokta[SAG_GOZ] = _halka(len(SAG_GOZ), 0.7, 0.6, 0.06)
    nokta[AGIZ] = _halka(len(AGIZ), 0.5, 0.85, 0.08)
    return FaceObs(timestamp_ms=1000, yuz_var=True, landmarks=nokta, jaw_open=0.1)


def _renk_var(img: np.ndarray, renk: tuple[int, int, int], bolge: tuple[slice, slice]) -> bool:
    parca = img[bolge].astype(int)
    fark = np.abs(parca - np.array(renk)).sum(axis=-1)
    return bool((fark < 30).any())


SOL_GOZ_BOLGE = (slice(230, 340), slice(120, 260))
AGIZ_BOLGE = (slice(330, 480), slice(220, 420))


def test_acik_goz_yesil_kapali_goz_kirmizi_cizilir():
    acik = _bos_kare()
    isaretle(acik, _yuz(), CizimBilgisi(t_s=1.0, durum="uyanik", goz_skor=0.1, goz_esik=0.5))
    assert _renk_var(acik, GOZ_ACIK, SOL_GOZ_BOLGE)
    assert not _renk_var(acik, GOZ_KAPALI, SOL_GOZ_BOLGE)

    kapali = _bos_kare()
    isaretle(kapali, _yuz(), CizimBilgisi(t_s=1.0, durum="uyanik", goz_skor=0.9, goz_esik=0.5))
    assert _renk_var(kapali, GOZ_KAPALI, SOL_GOZ_BOLGE)
    assert not _renk_var(kapali, GOZ_ACIK, SOL_GOZ_BOLGE)


def test_goz_kalibrasyonunda_esik_yokken_goz_acik_renkte_cizilir():
    img = _bos_kare()
    isaretle(img, _yuz(), CizimBilgisi(t_s=1.0, durum="uyanik", goz_skor=0.9, goz_esik=None))
    assert _renk_var(img, GOZ_ACIK, SOL_GOZ_BOLGE)


def test_agiz_esige_gore_renk_degistirir():
    kapali = _bos_kare()
    isaretle(kapali, _yuz(), CizimBilgisi(t_s=1.0, durum="uyanik", jaw_open=0.1, jaw_esik=0.5))
    assert _renk_var(kapali, AGIZ_KAPALI, AGIZ_BOLGE)

    acik = _bos_kare()
    isaretle(acik, _yuz(), CizimBilgisi(t_s=1.0, durum="uyanik", jaw_open=0.7, jaw_esik=0.5))
    assert _renk_var(acik, AGIZ_ACIK, AGIZ_BOLGE)
    assert not _renk_var(acik, AGIZ_KAPALI, AGIZ_BOLGE)


def test_bilgi_bandi_durum_rengini_serit_olarak_gosterir():
    for durum, renk in DURUM_RENGI.items():
        img = _bos_kare()
        isaretle(img, FaceObs(), CizimBilgisi(t_s=0.0, durum=durum))
        assert tuple(int(c) for c in img[5, 5]) == renk
        # Bandın sağ alt köşesi siyah, bandın altı dokunulmamış.
        assert tuple(int(c) for c in img[BAND_YUKSEKLIGI - 2, GENISLIK - 2]) == (0, 0, 0)
        assert (img[BAND_YUKSEKLIGI + 1 :] == 127).all()


def test_yuz_yokken_yuz_cizgisi_yok_ve_hata_yok():
    img = _bos_kare()
    isaretle(img, FaceObs(yuz_var=False), CizimBilgisi(t_s=2.0, durum="belirsiz"))
    assert (img[BAND_YUKSEKLIGI + 1 :] == 127).all()


def test_uyari_yazisi_yalniz_uc_saniye_gorunur():
    sag_ust = (slice(20, 70), slice(GENISLIK - 200, GENISLIK))

    taze = _bos_kare()
    isaretle(taze, FaceObs(), CizimBilgisi(t_s=10.0, durum="yorgun", son_uyari_t_s=9.0))
    assert _renk_var(taze, (0, 215, 255), sag_ust)

    eski = _bos_kare()
    isaretle(eski, FaceObs(), CizimBilgisi(t_s=10.0, durum="yorgun", son_uyari_t_s=5.0))
    assert not _renk_var(eski, (0, 215, 255), sag_ust)


def test_ses_aktifken_kirmizi_cerceve_ve_ses_yazisi_cizilir():
    ses = _bos_kare()
    isaretle(ses, FaceObs(), CizimBilgisi(t_s=10.0, durum="yorgun", ses_aktif=True))
    kenar = (slice(200, 300), slice(0, 6))
    assert _renk_var(ses, (60, 60, 240), kenar)
    sag_ses = (slice(85, 125), slice(GENISLIK - 200, GENISLIK))
    assert _renk_var(ses, (60, 60, 240), sag_ses)

    sessiz = _bos_kare()
    isaretle(sessiz, FaceObs(), CizimBilgisi(t_s=10.0, durum="yorgun", ses_aktif=False))
    assert not _renk_var(sessiz, (60, 60, 240), kenar)
