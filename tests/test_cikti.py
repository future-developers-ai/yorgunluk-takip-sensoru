"""app/alert.py ve app/output.py birim testleri (ClickUp G4)."""

import io
import json

import pytest

from app.alert import uyarilari_uret
from app.output import (
    PANEL_ALANLARI,
    PanelCiktisi,
    json_satiri,
    kararlardan_json_kayitlari,
)
from contracts import Decision
from eval.olcutler import VideoSonucu, yorgun_uyari_sayisi
from yorgunluk.config import UyariAyari


def _ayar(bekleme_s: float = 10.0, json_periyot_s: float = 1.0) -> UyariAyari:
    return UyariAyari(bekleme_s=bekleme_s, json_periyot_s=json_periyot_s)


def test_hafif_uykulu_yazi_yorgun_yazi_ve_ses():
    kararlar = [
        Decision(t_s=0.0, durum="uyanik", baslangic_s=0.0),
        Decision(t_s=5.0, durum="hafif_uykulu", baslangic_s=5.0, neden="esneme_2_3dk"),
        Decision(t_s=8.0, durum="yorgun", baslangic_s=8.0, neden="goz_kapali_1.6s"),
        Decision(t_s=10.0, durum="belirsiz", baslangic_s=10.0, neden="karanlik"),
    ]
    uyarilar = uyarilari_uret(kararlar, _ayar())

    assert len(uyarilar) == 2
    # hafif_uykulu -> yalnızca yazı
    assert uyarilar[0].durum == "hafif_uykulu"
    assert uyarilar[0].seviye == "yazi"
    assert uyarilar[0].ses is False
    assert uyarilar[0].mesaj
    # yorgun -> yazı ve ses
    assert uyarilar[1].durum == "yorgun"
    assert uyarilar[1].seviye == "ses"
    assert uyarilar[1].ses is True
    assert uyarilar[1].mesaj


def test_bekleme_suresi_icinde_ikinci_uyari_cikmaz():
    kararlar = [
        Decision(t_s=10.0, durum="yorgun", baslangic_s=10.0, neden="goz_kapali_1.6s"),
        Decision(t_s=12.0, durum="yorgun", baslangic_s=10.0, neden="goz_kapali_1.6s"),
        Decision(t_s=19.5, durum="yorgun", baslangic_s=10.0, neden="goz_kapali_1.6s"),
        # 10.0 + 10.0 = 20.0 sn bekleme süresi doldu -> ikinci uyarı çıkmalı
        Decision(t_s=20.0, durum="yorgun", baslangic_s=10.0, neden="goz_kapali_1.6s"),
    ]
    uyarilar = uyarilari_uret(kararlar, _ayar(bekleme_s=10.0))

    assert [u.t_s for u in uyarilar] == [10.0, 20.0]


def test_her_json_satiri_belgelenen_alanlari_icerir():
    akis = io.StringIO()
    cikti = PanelCiktisi(_ayar(bekleme_s=10.0, json_periyot_s=1.0), akis=akis)
    kararlar = [
        Decision(t_s=0.0, durum="uyanik", baslangic_s=0.0),
        Decision(t_s=0.5, durum="uyanik", baslangic_s=0.0),  # 1 sn dolmadı, durum aynı -> yazılmaz
        Decision(t_s=1.0, durum="uyanik", baslangic_s=0.0),  # 1 sn doldu -> yazılır
        Decision(t_s=1.2, durum="hafif_uykulu", baslangic_s=1.2, neden="esneme_2_3dk"),
        Decision(t_s=2.0, durum="yorgun", baslangic_s=2.0, neden="goz_kapali_1.6s"),
        Decision(t_s=3.0, durum="yorgun", baslangic_s=2.0, neden="goz_kapali_1.6s"),
    ]
    for karar in kararlar:
        cikti.isle(karar)

    satirlar = [s for s in akis.getvalue().splitlines() if s.strip()]
    assert len(satirlar) == 5

    for satir in satirlar:
        veri = json.loads(satir)
        assert set(veri.keys()) == set(PANEL_ALANLARI)
        assert isinstance(veri["t_s"], (int, float))
        assert isinstance(veri["durum"], str)
        assert isinstance(veri["neden"], str)
        assert isinstance(veri["uyari"], bool)

    sonuc_uyari = [json.loads(s)["uyari"] for s in satirlar]
    assert sonuc_uyari == [False, False, True, True, False]


def test_toplu_olcum_olcutler_ile_uyumlu():
    kararlar = [
        Decision(t_s=0.0, durum="uyanik", baslangic_s=0.0),
        Decision(t_s=5.0, durum="yorgun", baslangic_s=5.0, neden="goz_kapali_1.6s"),
        Decision(t_s=6.0, durum="yorgun", baslangic_s=5.0, neden="goz_kapali_1.6s"),
        Decision(t_s=15.0, durum="yorgun", baslangic_s=5.0, neden="goz_kapali_1.6s"),
    ]
    kayitlar = kararlardan_json_kayitlari(kararlar, _ayar(bekleme_s=10.0))
    video = VideoSonucu(katilimci=13, sinif=10, sure_s=20.0, kayitlar=kayitlar)
    assert yorgun_uyari_sayisi(video) == 2


def test_eksik_json_alani_hata_verir():
    with pytest.raises(ValueError, match="eksik alan"):
        json_satiri({"t_s": 1.0, "durum": "uyanik"})
