"""G3 kabul senaryoları ve G2→G3 akışı; gerçek video/kamera gerektirmez."""

import json
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from contracts import FaceObs, Features
from features.eye import GozOlcer
from rules.goz_isaretleri import GozIsaretAyari, ayar_oku, goz_isaretleri

AYAR = GozIsaretAyari(1.5, 0.15, 40)


def olcum(**alanlar):
    temel = {
        "t_s": 5.0,
        "yuz_var": True,
        "goz_kapali_skor": 0.05,
        "perclos": 0.0,
        "kapali_sure_s": 0.0,
        "parlaklik": 120.0,
    }
    temel.update(alanlar)
    return Features(**temel)


def senaryo(ad):
    yol = Path(__file__).parent / "fixtures" / f"{ad}.json"
    return json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]


def test_normal_operator_isaret_uretmez():
    for kayit in senaryo("normal_operator"):
        assert goz_isaretleri(Features(**kayit["features"]), AYAR) == []


def test_uzun_kapanma_ilk_esik_asilan_karede_cikar():
    sonuc = []
    for sure in (0, 1.4, 1.5, 1.6, 1.7):
        sonuc.extend(goz_isaretleri(olcum(t_s=10 + sure, kapali_sure_s=sure), AYAR))
    assert [s.ad for s in sonuc] == ["uzun_kapanma", "uzun_kapanma"]
    assert sonuc[0].t_s == pytest.approx(11.6)
    assert sonuc[0].guc == "guclu"
    assert sonuc[0].neden == "goz_kapali_1.6s"


def test_yuksek_perclos_zayif_isaret_uretir():
    (isaret,) = goz_isaretleri(olcum(perclos=0.2), AYAR)
    assert (isaret.ad, isaret.guc, isaret.t_s) == ("perclos_yuksek", "zayif", 5.0)
    assert isaret.neden == "perclos_0.2_esik_0.15"


def test_yuz_yokken_yuksek_degerlere_ragmen_isaret_yok():
    assert goz_isaretleri(olcum(yuz_var=False, kapali_sure_s=3, perclos=0.8), AYAR) == []
    assert goz_isaretleri(None, AYAR) == []


def test_karanlikta_yuksek_degerlere_ragmen_isaret_yok():
    assert goz_isaretleri(olcum(parlaklik=5, kapali_sure_s=3, perclos=0.8), AYAR) == []


def test_iki_kosul_birlikteyse_iki_isaret_de_korunur():
    sonuc = goz_isaretleri(olcum(kapali_sure_s=2, perclos=0.8), AYAR)
    assert [(s.ad, s.guc) for s in sonuc] == [
        ("uzun_kapanma", "guclu"),
        ("perclos_yuksek", "zayif"),
    ]


@pytest.mark.parametrize("alan,deger", [("kapali_sure_s", 1.5), ("perclos", 0.15)])
def test_esige_esit_deger_isaret_uretmez(alan, deger):
    assert goz_isaretleri(olcum(**{alan: deger}), AYAR) == []


def test_ortak_parlaklik_esigine_esit_kare_aydinlik_kabul_edilir():
    assert goz_isaretleri(olcum(parlaklik=40, kapali_sure_s=2), AYAR)[0].ad == "uzun_kapanma"


@pytest.mark.parametrize("parlaklik", [None, float("nan"), float("inf"), -1, 256])
def test_parlaklik_bilinmiyor_veya_gecersizse_isaret_yok(parlaklik):
    assert goz_isaretleri(olcum(parlaklik=parlaklik, kapali_sure_s=3, perclos=0.8), AYAR) == []


@pytest.mark.parametrize(
    "alan,deger",
    [
        ("kapali_sure_s", None),
        ("kapali_sure_s", float("nan")),
        ("kapali_sure_s", float("inf")),
        ("kapali_sure_s", -1),
        ("perclos", None),
        ("perclos", float("nan")),
        ("perclos", float("inf")),
        ("perclos", -0.1),
        ("perclos", 1.1),
    ],
)
def test_olculemeyen_ve_gecersiz_goz_degeri_isaret_uretmez(alan, deger):
    assert goz_isaretleri(olcum(**{alan: deger}), AYAR) == []


def test_bir_goz_olcumu_eksikse_diger_gecerli_isaret_kaybolmaz():
    assert goz_isaretleri(olcum(kapali_sure_s=None, perclos=0.2), AYAR)[0].ad == "perclos_yuksek"
    assert goz_isaretleri(olcum(kapali_sure_s=2, perclos=None), AYAR)[0].ad == "uzun_kapanma"


def test_mevcut_uzun_kapanma_senaryosunun_isaretleri():
    for kayit in senaryo("uzun_goz_kapanmasi"):
        sonuc = goz_isaretleri(Features(**kayit["features"]), AYAR)
        assert [s.ad for s in sonuc] == [s["ad"] for s in kayit["isaretler"]]


def test_g2_olcumu_g3_isaretine_dogrudan_baglanir():
    olcer = GozOlcer(acik_goz_skor=0.05)
    guclu = []
    for kayit in senaryo("uzun_goz_kapanmasi"):
        sonuc = goz_isaretleri(olcer.obs_guncelle(FaceObs(**kayit["face_obs"])), AYAR)
        guclu.extend(s for s in sonuc if s.ad == "uzun_kapanma")
    assert len(guclu) == 1 and guclu[0].t_s == pytest.approx(2.6)
    assert guclu[0].neden == "goz_kapali_1.6s"


def test_g2_kalibrasyonunda_isaret_uretilmez():
    olcer = GozOlcer()
    for t in (0, 10, 29):
        feat = olcer.guncelle(t, True, 0.05, 0.05, 120)
        assert feat.perclos is None and feat.kapali_sure_s is None
        assert goz_isaretleri(feat, AYAR) == []


def test_esikler_dosyadan_okunur_ve_sonucu_degistirir(tmp_path):
    yol = tmp_path / "config.toml"
    yol.write_text(
        "[eye]\nuzun_kapanma_s=2.0\nperclos_esik=0.4\n"
        "kalibrasyon_canli_s=30\n[visibility]\nparlaklik_esik=10\n",
        encoding="utf-8",
    )
    ayar = ayar_oku(yol)
    assert ayar == GozIsaretAyari(2, 0.4, 10)
    assert goz_isaretleri(olcum(kapali_sure_s=1.6, perclos=0.3), ayar) == []
    assert goz_isaretleri(olcum(parlaklik=9, kapali_sure_s=3), ayar) == []
    assert goz_isaretleri(olcum(parlaklik=15, kapali_sure_s=3), ayar)[0].ad == "uzun_kapanma"


def test_eksik_ayar_anlasilir_hata_verir(tmp_path):
    yol = tmp_path / "config.toml"
    yol.write_text("[eye]\nperclos_esik=0.2\n[visibility]\nparlaklik_esik=40\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\[eye\].uzun_kapanma_s"):
        ayar_oku(yol)


def test_repodaki_ayarlar_okunur():
    # G5 eşik seçimi bu testi bozmaz; okuyucu mevcut dosyayı kullanmalıdır.
    ham = tomllib.loads((Path(__file__).parents[1] / "config.toml").read_text(encoding="utf-8"))
    assert ayar_oku() == GozIsaretAyari(
        ham["eye"]["uzun_kapanma_s"],
        ham["eye"]["perclos_esik"],
        ham["visibility"]["parlaklik_esik"],
    )


@pytest.mark.parametrize(
    "alan,deger",
    [
        ("uzun_kapanma_s", 0),
        ("uzun_kapanma_s", float("nan")),
        ("perclos_esik", -0.1),
        ("perclos_esik", 1.1),
        ("parlaklik_esik", -1),
        ("parlaklik_esik", float("inf")),
    ],
)
def test_gecersiz_ayarlar_reddedilir(alan, deger):
    with pytest.raises(ValueError):
        replace(AYAR, **{alan: deger})


def test_gecersiz_isaret_zamani_reddedilir():
    with pytest.raises(ValueError, match="t_s"):
        goz_isaretleri(olcum(t_s=float("nan"), kapali_sure_s=2), AYAR)


def test_neden_kapanma_suresini_esige_yuvarlamaz():
    (isaret,) = goz_isaretleri(olcum(kapali_sure_s=1.51), AYAR)
    assert isaret.neden == "goz_kapali_1.51s"
