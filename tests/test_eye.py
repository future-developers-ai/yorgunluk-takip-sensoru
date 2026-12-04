"""G2 göz ölçümü: gerçek video ve kamera kullanmadan kabul kontrolleri."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from contracts import FaceObs, Features
from features.eye import GozAyari, GozOlcer, ayar_oku

AYAR = GozAyari(30.0, 60.0, 60.0, 0.5)


def kare(olcer, t, skor=0.05, yuz=True):
    return olcer.guncelle(t, yuz, skor, skor)


def test_iki_goz_ortalamasi_ve_sozlesme():
    obs = FaceObs(
        timestamp_ms=250, yuz_var=True, eye_blink_left=0.2, eye_blink_right=0.4, parlaklik=120
    )
    sonuc = GozOlcer(AYAR, acik_goz_skor=0.05).obs_guncelle(obs)
    assert isinstance(sonuc, Features)
    assert sonuc.t_s == 0.25
    assert sonuc.goz_kapali_skor == pytest.approx(0.3)
    assert sonuc.parlaklik == 120


def test_parquet_skor_sozlugu_de_kullanilabilir():
    obs = FaceObs(yuz_var=True, blendshapes={"eyeBlinkLeft": 0.2, "eyeBlinkRight": 0.6})
    sonuc = GozOlcer(AYAR, acik_goz_skor=0.05).obs_guncelle(obs)
    assert sonuc.goz_kapali_skor == pytest.approx(0.4)


@pytest.mark.parametrize("mod,sure", [("canli", 30), ("veri_seti", 60)])
def test_kalibrasyon_suresi_ve_karelerin_perclostan_dislanmasi(mod, sure):
    olcer = GozOlcer(AYAR, mod=mod)
    for t in range(sure):
        sonuc = kare(olcer, t, 0.1)
        assert sonuc.perclos is None and sonuc.kapali_sure_s is None
        assert not olcer.kalibre_mi
    # Sınırdaki kare kalibrasyona girmez; ilk ölçüm karesidir.
    sonuc = kare(olcer, sure, 0.9)
    assert olcer.kalibre_mi
    assert olcer.acik_goz_skor == pytest.approx(0.1)
    assert olcer.kapali_esik == pytest.approx(0.55)
    assert sonuc.perclos == 1
    assert sonuc.kapali_sure_s == 0


def test_kalibrasyon_goz_kirpmasina_karsi_medyan_kullanir():
    olcer = GozOlcer(AYAR)
    for t, skor in enumerate([0.1, 0.1, 0.95, 0.1, 0.1]):
        kare(olcer, t, skor)
    kare(olcer, 30)
    assert olcer.acik_goz_skor == pytest.approx(0.1)


def test_kisiye_ozel_esik_ve_sinif_0_kalibrasyonunun_tasinmasi():
    uyanik = GozOlcer(AYAR, mod="veri_seti")
    kare(uyanik, 0, 0.3)
    kare(uyanik, 60, 0.3)
    for _sinif in (5, 10):
        diger = GozOlcer(AYAR, acik_goz_skor=uyanik.acik_goz_skor)
        assert diger.kapali_esik == pytest.approx(0.65)
        assert kare(diger, 0, 0.6).kapali_sure_s == 0
        assert kare(diger, 1, 0.9).kapali_sure_s == 0
        assert kare(diger, 2.6, 0.9).kapali_sure_s == pytest.approx(1.6, abs=0.1)


def test_uzun_kapanma_mevcut_sahte_dizide_01_saniye_hassasiyetle():
    yol = Path(__file__).parent / "fixtures" / "uzun_goz_kapanmasi.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    # Bu seyrek sözleşme dizisinde 30/60 saniyelik kalibrasyon yoktur.
    olcer = GozOlcer(AYAR, acik_goz_skor=0.05)
    for kayit in kayitlar:
        sonuc = olcer.obs_guncelle(FaceObs(**kayit["face_obs"]))
        assert sonuc.kapali_sure_s == pytest.approx(kayit["features"]["kapali_sure_s"], abs=0.1)


def test_perclos_kare_oranidir_sure_orani_degil():
    olcer = GozOlcer(AYAR, acik_goz_skor=0.05)
    for t, skor in [(0, 0.05), (0.1, 0.9), (1, 0.9), (10, 0.05)]:
        sonuc = kare(olcer, t, skor)
    assert sonuc.perclos == 0.5
    # 60 saniyelik pencere ilerleyince eski kareler çıkar.
    assert kare(olcer, 60.1, 0.05).perclos == pytest.approx(1 / 3)
    assert kare(olcer, 71, 0.05).perclos == 0


def test_yuz_yokken_none_ve_kapanma_suresi_sifirlanir():
    olcer = GozOlcer(AYAR, acik_goz_skor=0.05)
    kare(olcer, 0, 0.9)
    assert kare(olcer, 1.6, 0.9).kapali_sure_s == pytest.approx(1.6)
    assert olcer.obs_guncelle(FaceObs(timestamp_ms=1700, yuz_var=False)) is None
    assert kare(olcer, 2, 0.9).kapali_sure_s == 0
    # Yüzsüz kare açık göz varsayılmaz; geçerli 4 karenin hepsi kapalıdır.
    assert kare(olcer, 3, 0.9).perclos == 1
    assert kare(olcer, 4, 0.05).kapali_sure_s == 0


@pytest.mark.parametrize("skor", [None, float("nan"), float("inf"), -0.1, 1.1])
def test_eksik_ve_gecersiz_skor_kapali_sayilmaz(skor):
    olcer = GozOlcer(AYAR, acik_goz_skor=0.05)
    kare(olcer, 0, 0.9)
    assert olcer.guncelle(1, True, skor, 0.9) is None
    assert kare(olcer, 2, 0.9).kapali_sure_s == 0


def test_yuzsuz_kareler_kalibrasyona_girmez():
    olcer = GozOlcer(AYAR)
    kare(olcer, 0, 0.9, yuz=False)
    kare(olcer, 1, 0.2)
    kare(olcer, 30, 0.9)
    assert olcer.acik_goz_skor == pytest.approx(0.2)


def test_bos_kalibrasyon_sessizce_uydurulmaz():
    olcer = GozOlcer(AYAR)
    assert kare(olcer, 0, yuz=False) is None
    with pytest.raises(ValueError, match="Kalibrasyon aralığında"):
        kare(olcer, 30)
    assert not olcer.kalibre_mi


def test_tam_kapali_gozle_kalibrasyon_reddedilir():
    olcer = GozOlcer(AYAR)
    kare(olcer, 0, 1)
    with pytest.raises(ValueError, match="gözler kapalı"):
        kare(olcer, 30)
    assert not olcer.kalibre_mi


@pytest.mark.parametrize("zaman", [-1, 1, 0.5, float("nan"), float("inf")])
def test_gecersiz_ve_artmayan_zaman(zaman):
    olcer = GozOlcer(AYAR, acik_goz_skor=0.05)
    kare(olcer, 1)
    with pytest.raises(ValueError, match="t_s"):
        kare(olcer, zaman)


def test_config_olcum_ayarlarini_okur_ve_eksigi_bildirir(tmp_path):
    assert ayar_oku() == AYAR
    yol = tmp_path / "config.toml"
    yol.write_text("[eye]\nperclos_pencere_s = 60\n", encoding="utf-8")
    with pytest.raises(ValueError, match="kalibrasyon_canli_s"):
        ayar_oku(yol)


@pytest.mark.parametrize(
    "alan,deger",
    [
        ("perclos_pencere_s", 0),
        ("kalibrasyon_canli_s", -1),
        ("kalibrasyon_veri_s", float("nan")),
        ("kapali_esik_orani", 1),
    ],
)
def test_gecersiz_ayarlar(alan, deger):
    with pytest.raises(ValueError):
        replace(AYAR, **{alan: deger})
