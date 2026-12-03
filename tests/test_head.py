"""features/head.py: baş açısı hesaplama, kalibrasyon ve pitch hızı testleri."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from contracts import FaceObs
from features.head import (
    CANLI_KALIBRASYON_S,
    VERI_SETI_KALIBRASYON_S,
    BasOlcer,
    matristen_acilar,
)


def _donus_matrisi(yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0) -> np.ndarray:
    """Verilen derece açılarından 4×4 dönüş matrisi üretir."""
    m = np.eye(4, dtype=float)
    m[:3, :3] = Rotation.from_euler("YXZ", [yaw, pitch, roll], degrees=True).as_matrix()
    return m


def test_birim_matris_sifir_aci_verir():
    yaw, pitch, roll = matristen_acilar(np.eye(4))
    assert (yaw, pitch, roll) == pytest.approx((0.0, 0.0, 0.0), abs=1e-6)


def test_saga_sola_ve_one_egilme_isaretleri():
    saga = matristen_acilar(_donus_matrisi(yaw=25.0))
    sola = matristen_acilar(_donus_matrisi(yaw=-25.0))
    one = matristen_acilar(_donus_matrisi(pitch=20.0))
    geriye = matristen_acilar(_donus_matrisi(pitch=-15.0))
    yana = matristen_acilar(_donus_matrisi(roll=12.0))

    assert saga[0] == pytest.approx(25.0, abs=1e-5)
    assert sola[0] == pytest.approx(-25.0, abs=1e-5)
    assert one[1] == pytest.approx(20.0, abs=1e-5)
    assert geriye[1] == pytest.approx(-15.0, abs=1e-5)
    assert yana[2] == pytest.approx(12.0, abs=1e-5)


def test_duz_16_elemanli_ve_3x3_matris_destegi():
    m4 = _donus_matrisi(yaw=18.0, pitch=12.0, roll=-5.0)
    assert matristen_acilar(m4.reshape(16)) == pytest.approx((18.0, 12.0, -5.0), abs=1e-5)
    assert matristen_acilar(m4[:3, :3]) == pytest.approx((18.0, 12.0, -5.0), abs=1e-5)


def test_gecersiz_matris_reddedilir():
    with pytest.raises(ValueError):
        matristen_acilar(np.zeros((2, 2)))
    nan_m = np.eye(4)
    nan_m[0, 0] = np.nan
    with pytest.raises(ValueError):
        matristen_acilar(nan_m)


def test_canli_kalibrasyon_egik_kamerayi_sifirlar():
    """Telefon masada yukarı eğik (-22° pitch, +8° yaw) dururken düz bakış 0° olmalı."""
    olcer = BasOlcer(kalibrasyon_s=CANLI_KALIBRASYON_S)
    notr = _donus_matrisi(yaw=8.0, pitch=-22.0, roll=3.0)

    for t in range(0, 31):
        olcum = olcer.guncelle(float(t), True, notr)

    assert olcer.kalibre_mi is True
    assert olcum.kalibre_mi is True
    assert olcum.yaw_deg == pytest.approx(0.0, abs=1e-4)
    assert olcum.pitch_deg == pytest.approx(0.0, abs=1e-4)
    assert olcum.roll_deg == pytest.approx(0.0, abs=1e-4)

    # Nötr duruşa göre 20° öne eğilme
    egik = notr.copy()
    egik[:3, :3] = notr[:3, :3] @ Rotation.from_euler("X", 20.0, degrees=True).as_matrix()
    sonra = olcer.guncelle(31.0, True, egik)
    assert sonra.pitch_deg == pytest.approx(20.0, abs=1e-4)
    assert sonra.yaw_deg == pytest.approx(0.0, abs=1e-4)


def test_kalibrasyon_kisa_sapmalara_dayanikli():
    """60 saniyelik kalibrasyon penceresinde birkaç saniyelik yan bakış nötr açıyı bozmaz."""
    olcer = BasOlcer(kalibrasyon_s=VERI_SETI_KALIBRASYON_S)
    notr = _donus_matrisi(yaw=-5.0, pitch=-15.0, roll=0.0)
    sapma = _donus_matrisi(yaw=45.0, pitch=10.0, roll=0.0)

    for t in range(0, 61):
        m = sapma if 10 <= t <= 14 else notr
        olcer.guncelle(float(t), True, m)

    assert olcer.kalibre_mi is True
    son = olcer.guncelle(62.0, True, notr)
    assert abs(son.yaw_deg) < 1.0
    assert abs(son.pitch_deg) < 1.0
    assert abs(son.roll_deg) < 1.0


def test_kalibre_et_ve_notr_aktarimi():
    """Uyanık videoda bulunan nötr açılar başka bir videoya aktarılabilir."""
    uyanik = BasOlcer(kalibrasyon_s=VERI_SETI_KALIBRASYON_S)
    notr = _donus_matrisi(yaw=10.0, pitch=-18.0, roll=-4.0)
    uyanik.kalibre_et([notr, None, notr, notr])

    uykulu = BasOlcer(notr_acilar=uyanik.notr_acilar)
    assert uykulu.kalibre_mi is True
    duz = uykulu.guncelle(0.0, True, notr)
    assert (duz.yaw_deg, duz.pitch_deg, duz.roll_deg) == pytest.approx((0.0, 0.0, 0.0), abs=1e-4)


def test_pitch_degisim_hizi_hesabi():
    olcer = BasOlcer(kalibrasyon_s=0.0)
    ilk = olcer.guncelle(0.0, True, _donus_matrisi(pitch=0.0))
    ikinci = olcer.guncelle(0.5, True, _donus_matrisi(pitch=15.0))
    ucuncu = olcer.guncelle(1.0, True, _donus_matrisi(pitch=10.0))

    assert ilk.pitch_hizi_deg_s is None
    assert ikinci.pitch_hizi_deg_s == pytest.approx(30.0, abs=1e-4)
    assert ucuncu.pitch_hizi_deg_s == pytest.approx(-10.0, abs=1e-4)


def test_yuz_kaybi_hizi_sifirlar_ve_bos_olcum_doner():
    olcer = BasOlcer(kalibrasyon_s=0.0)
    olcer.guncelle(0.0, True, _donus_matrisi(pitch=0.0))
    kayip = olcer.guncelle(1.0, False, None)
    geri = olcer.guncelle(2.0, True, _donus_matrisi(pitch=25.0))
    devam = olcer.guncelle(2.5, True, _donus_matrisi(pitch=30.0))

    assert kayip.yuz_var is False
    assert kayip.yaw_deg is None
    assert kayip.pitch_deg is None
    assert kayip.pitch_hizi_deg_s is None
    # Yüz geri geldiğinde ilk karede sahte hız sıçraması olmamalı
    assert geri.pitch_hizi_deg_s is None
    assert devam.pitch_hizi_deg_s == pytest.approx(10.0, abs=1e-4)


def test_obs_guncelle_faceobs_ile_calisir():
    olcer = BasOlcer(kalibrasyon_s=0.0)
    obs = FaceObs(
        timestamp_ms=1500,
        yuz_var=True,
        transformation_matrix=_donus_matrisi(yaw=12.0, pitch=8.0, roll=0.0),
    )
    olcum = olcer.obs_guncelle(obs)
    assert olcum.t_s == pytest.approx(1.5)
    assert olcum.yaw_deg == pytest.approx(12.0, abs=1e-4)
    assert olcum.pitch_deg == pytest.approx(8.0, abs=1e-4)


def test_geri_giden_zaman_reddedilir():
    olcer = BasOlcer(kalibrasyon_s=0.0)
    olcer.guncelle(2.0, True, np.eye(4))
    with pytest.raises(ValueError):
        olcer.guncelle(1.0, True, np.eye(4))


def test_ema_yumusatma_titresimi_azaltir():
    olcer = BasOlcer(kalibrasyon_s=0.0, yumusatma_alfa=0.4)
    ilk = olcer.guncelle(0.0, True, _donus_matrisi(pitch=0.0))
    ikinci = olcer.guncelle(0.1, True, _donus_matrisi(pitch=10.0))
    assert ilk.pitch_deg == pytest.approx(0.0, abs=1e-4)
    assert ikinci.pitch_deg == pytest.approx(4.0, abs=1e-4)
    with pytest.raises(ValueError):
        BasOlcer(yumusatma_alfa=0.0)


@pytest.mark.parametrize("ad", ["normal_operator", "bas_dusmesi_yuz_kaybi", "kitap_okuma"])
def test_sahte_senaryolarla_hatasiz_calisir(ad):
    yol = Path(__file__).parent / "fixtures" / f"{ad}.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    olcer = BasOlcer(kalibrasyon_s=0.0)
    for kayit in kayitlar:
        obs_dict = kayit["face_obs"]
        mat = obs_dict["transformation_matrix"]
        obs = FaceObs(
            timestamp_ms=obs_dict["timestamp_ms"],
            yuz_var=obs_dict["yuz_var"],
            transformation_matrix=None if mat is None else np.asarray(mat, dtype=float),
        )
        olcum = olcer.obs_guncelle(obs)
        assert olcum.yuz_var is obs.yuz_var
        if obs.yuz_var:
            assert olcum.yaw_deg is not None
            assert olcum.pitch_deg is not None
            assert olcum.roll_deg is not None
        else:
            assert olcum.yaw_deg is None
            assert olcum.pitch_deg is None
