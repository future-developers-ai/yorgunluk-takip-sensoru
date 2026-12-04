"""rules/bas_dusmesi.py: baş düşmesi işareti birim testleri (ClickUp G3)."""

import json
from pathlib import Path

import pytest

from contracts import Features
from rules.bas_dusmesi import BasAyari, BasDusmesiKurali, bas_ayari_oku, bas_dusmesi_isareti
from yorgunluk.config import VisibilityAyari

BAS_AYARI = BasAyari(pitch_esik_derece=20.0, pitch_hiz_esik=15.0, goz_kapali_esik=0.5)
VIS_AYARI = VisibilityAyari(yuz_kayip_s=1.0, parlaklik_esik=40.0, yaw_esik_derece=60.0)


def test_hizli_bas_dusmesi_ve_kapali_goz_isaret_uretir():
    isaret = bas_dusmesi_isareti(
        t_s=12.4,
        yuz_var=True,
        pitch_deg=25.0,
        pitch_hizi_deg_s=22.0,
        goz_kapali_skor=0.85,
        parlaklik=110.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is not None
    assert isaret.ad == "bas_dusmesi"
    assert isaret.guc == "guclu"
    assert isaret.t_s == pytest.approx(12.4)
    assert isaret.neden == "bas_dusmesi_25derece"


def test_bas_egik_goz_acik_okuma_isaret_uretmez():
    isaret = bas_dusmesi_isareti(
        t_s=10.0,
        yuz_var=True,
        pitch_deg=30.0,
        pitch_hizi_deg_s=25.0,
        goz_kapali_skor=0.10,
        parlaklik=120.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is None


def test_yavasca_asagi_bakma_isaret_uretmez():
    isaret = bas_dusmesi_isareti(
        t_s=15.0,
        yuz_var=True,
        pitch_deg=26.0,
        pitch_hizi_deg_s=4.0,
        goz_kapali_skor=0.80,
        parlaklik=120.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is None


def test_bas_hareketi_olmadan_kisa_goz_kirpma_isaret_uretmez():
    isaret = bas_dusmesi_isareti(
        t_s=5.0,
        yuz_var=True,
        pitch_deg=2.0,
        pitch_hizi_deg_s=1.0,
        goz_kapali_skor=0.95,
        parlaklik=120.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is None


def test_yuz_yoksa_isaret_uretmez():
    isaret = bas_dusmesi_isareti(
        t_s=20.0,
        yuz_var=False,
        pitch_deg=30.0,
        pitch_hizi_deg_s=30.0,
        goz_kapali_skor=0.90,
        parlaklik=120.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is None


def test_karanlik_goruntude_isaret_uretmez():
    isaret = bas_dusmesi_isareti(
        t_s=22.0,
        yuz_var=True,
        pitch_deg=28.0,
        pitch_hizi_deg_s=24.0,
        goz_kapali_skor=0.90,
        parlaklik=15.0,
        bas_ayari=BAS_AYARI,
        gorunurluk_ayari=VIS_AYARI,
    )
    assert isaret is None


def test_repodaki_head_ayari_okunur():
    ayar = bas_ayari_oku()
    assert ayar.pitch_esik_derece > 0
    assert ayar.pitch_hiz_esik > 0
    assert 0 < ayar.goz_kapali_esik < 1


@pytest.mark.parametrize(
    ("ad", "beklenen_var"),
    [
        ("bas_dusmesi_yuz_kaybi", True),
        ("kitap_okuma", False),
        ("normal_operator", False),
        ("karanlik", False),
    ],
)
def test_sahte_senaryolar(ad, beklenen_var):
    yol = Path(__file__).parent / "fixtures" / f"{ad}.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    kural = BasDusmesiKurali(bas_ayari=BAS_AYARI, gorunurluk_ayari=VIS_AYARI)
    isaretler = []
    for kayit in kayitlar:
        oz = Features(**kayit["features"])
        sonuc = kural.degerlendir(oz)
        if sonuc is not None:
            isaretler.append(sonuc)
    assert bool(isaretler) is beklenen_var
