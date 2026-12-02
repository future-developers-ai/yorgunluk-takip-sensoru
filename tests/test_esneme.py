"""rules/esneme_isareti.py birim testleri (ClickUp G3)."""

import json
from pathlib import Path

from contracts import Features
from features.mouth import AgizOlcer
from rules.esneme_isareti import esneme_isareti
from yorgunluk.config import AgizAyari, VisibilityAyari


def _agiz_ayari() -> AgizAyari:
    return AgizAyari(jaw_esik=0.5, min_sure_s=1.0, pencere_dk=3.0, sik_esneme_esik=2)


def _vis_ayari() -> VisibilityAyari:
    return VisibilityAyari(yuz_kayip_s=1.0, parlaklik_esik=40.0, yaw_esik_derece=60.0)


def test_konusmada_isaret_yok():
    agiz = _agiz_ayari()
    vis = _vis_ayari()
    olcer = AgizOlcer(agiz)
    konusma = [
        (0.0, 0.10),
        (0.3, 0.75),
        (0.7, 0.20),
        (1.0, 0.72),
        (1.4, 0.15),
        (1.8, 0.80),
        (2.1, 0.10),
    ]
    for t_s, jaw in konusma:
        feat = olcer.guncelle(t_s, True, jaw, parlaklik=120.0)
        assert esneme_isareti(feat, agiz, vis) is None


def test_tek_esnemede_isaret_yok():
    agiz = _agiz_ayari()
    vis = _vis_ayari()
    olcer = AgizOlcer(agiz)
    adimlar = [
        (0.0, 0.05),
        (10.0, 0.90),
        (11.2, 0.90),
        (12.0, 0.05),
    ]
    for t_s, jaw in adimlar:
        feat = olcer.guncelle(t_s, True, jaw, parlaklik=120.0)
        assert esneme_isareti(feat, agiz, vis) is None


def test_birkac_dakikada_iki_esneme_sik_esneme_uretir():
    agiz = _agiz_ayari()
    vis = _vis_ayari()
    olcer = AgizOlcer(agiz)
    adimlar = [
        (0.0, 0.05),
        (10.0, 0.90),
        (11.2, 0.90),
        (12.0, 0.05),
        (90.0, 0.90),
        (91.2, 0.90),
    ]
    son_isaret = None
    for t_s, jaw in adimlar:
        feat = olcer.guncelle(t_s, True, jaw, parlaklik=120.0)
        son_isaret = esneme_isareti(feat, agiz, vis)

    assert son_isaret is not None
    assert son_isaret.ad == "sik_esneme"
    assert son_isaret.guc == "zayif"
    assert son_isaret.t_s == 91.2
    assert son_isaret.neden == "esneme_2_3dk"


def test_yuz_yoksa_veya_karanliksa_isaret_yok():
    agiz = _agiz_ayari()
    vis = _vis_ayari()

    assert esneme_isareti(None, agiz, vis) is None

    yuz_yok = Features(t_s=5.0, yuz_var=False, esneme_sayisi=3, parlaklik=120.0)
    assert esneme_isareti(yuz_yok, agiz, vis) is None

    karanlik = Features(t_s=6.0, yuz_var=True, esneme_sayisi=3, parlaklik=15.0)
    assert esneme_isareti(karanlik, agiz, vis) is None


def test_iki_esneme_senaryo_dosyasi_ile_uyumlu():
    yol = Path(__file__).parent / "fixtures" / "iki_esneme.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    for kayit in kayitlar:
        feat = Features(**kayit["features"])
        isaret = esneme_isareti(feat)
        beklenen = kayit["isaretler"]
        if not beklenen:
            assert isaret is None
        else:
            assert isaret is not None
            assert isaret.ad == beklenen[0]["ad"]
            assert isaret.guc == beklenen[0]["guc"]
            assert isaret.neden == beklenen[0]["neden"]
