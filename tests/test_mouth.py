"""features/mouth.py birim testleri."""

import json
from pathlib import Path

import pytest

from contracts import FaceObs
from features.mouth import AgizOlcer
from yorgunluk.config import AgizAyari


def _ayar() -> AgizAyari:
    return AgizAyari(jaw_esik=0.5, min_sure_s=1.0, pencere_dk=3.0, sik_esneme_esik=2)


def test_sahte_esneme_dizisinde_sayac_1_gosterir():
    olcer = AgizOlcer(_ayar())
    # Normal kapalı -> açık başlangıcı -> 1.2 sn kesintisiz açık -> kapanış
    adimlar = [
        (0.0, 0.05, 0),
        (10.0, 0.85, 0),
        (10.6, 0.90, 0),
        (11.2, 0.88, 1),
        (11.8, 0.80, 1),  # aynı esneme iki kez sayılmamalı
        (12.2, 0.08, 1),
    ]
    for t_s, jaw, beklenen in adimlar:
        feat = olcer.guncelle(t_s, True, jaw, parlaklik=120.0)
        assert feat is not None
        assert feat.esneme_sayisi == beklenen
        assert feat.jaw_open == pytest.approx(jaw)


def test_sahte_konusma_dizisinde_sayac_0_gosterir():
    olcer = AgizOlcer(_ayar())
    # Konuşmada ağız kısa kısa açılıp kapanır; min_sure_s (1.0s) kesintisiz aşılmaz
    adimlar = [
        (0.0, 0.10),
        (0.2, 0.72),
        (0.5, 0.78),
        (0.8, 0.20),
        (1.0, 0.75),
        (1.4, 0.70),
        (1.7, 0.15),
        (2.0, 0.80),
        (2.5, 0.25),
    ]
    for t_s, jaw in adimlar:
        feat = olcer.guncelle(t_s, True, jaw)
        assert feat is not None
        assert feat.esneme_sayisi == 0


def test_yuz_bulunamadiginda_none_doner_ve_acik_sure_sifirlanir():
    olcer = AgizOlcer(_ayar())
    assert olcer.guncelle(0.0, True, 0.85).esneme_sayisi == 0
    assert olcer.guncelle(0.7, False, None) is None
    # Yüz geri geldiğinde açık kalma süresi sıfırdan başlamalı
    assert olcer.guncelle(1.2, True, 0.85).esneme_sayisi == 0
    assert olcer.guncelle(2.2, True, 0.85).esneme_sayisi == 1


def test_son_n_dakika_penceresinden_eski_esnemeler_duser():
    olcer = AgizOlcer(_ayar())  # pencere_dk = 3.0 -> 180 sn
    olcer.guncelle(10.0, True, 0.85)
    assert olcer.guncelle(11.1, True, 0.85).esneme_sayisi == 1
    olcer.guncelle(12.0, True, 0.05)

    # 3 dakika (180 sn) dolunca ilk esneme (11.1) pencereden düşer: 191.1 - 11.1 == 180.0
    assert olcer.guncelle(191.0, True, 0.05).esneme_sayisi == 1
    assert olcer.guncelle(191.1, True, 0.05).esneme_sayisi == 0


def test_iki_esneme_sahte_senaryosu_ile_uyumlu():
    yol = Path(__file__).parent / "fixtures" / "iki_esneme.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    olcer = AgizOlcer()
    for kayit in kayitlar:
        obs_veri = kayit["face_obs"]
        obs = FaceObs(
            timestamp_ms=obs_veri["timestamp_ms"],
            yuz_var=obs_veri["yuz_var"],
            blendshapes=obs_veri["blendshapes"],
            eye_blink_left=obs_veri["eye_blink_left"],
            eye_blink_right=obs_veri["eye_blink_right"],
            jaw_open=obs_veri["jaw_open"],
            parlaklik=obs_veri["parlaklik"],
        )
        feat = olcer.obs_guncelle(obs)
        assert feat is not None
        assert feat.esneme_sayisi == kayit["features"]["esneme_sayisi"]


def test_bas_dusmesi_yuz_kaybi_senaryosunda_yuzsuz_kare_none():
    yol = Path(__file__).parent / "fixtures" / "bas_dusmesi_yuz_kaybi.json"
    kayitlar = json.loads(yol.read_text(encoding="utf-8"))["kayitlar"]
    olcer = AgizOlcer()
    for kayit in kayitlar:
        obs_veri = kayit["face_obs"]
        obs = FaceObs(
            timestamp_ms=obs_veri["timestamp_ms"],
            yuz_var=obs_veri["yuz_var"],
            blendshapes=obs_veri["blendshapes"],
            eye_blink_left=obs_veri["eye_blink_left"],
            eye_blink_right=obs_veri["eye_blink_right"],
            jaw_open=obs_veri["jaw_open"],
            parlaklik=obs_veri["parlaklik"],
        )
        feat = olcer.obs_guncelle(obs)
        if not obs.yuz_var:
            assert feat is None
        else:
            assert feat is not None and feat.esneme_sayisi == 0


def test_geri_giden_zaman_reddedilir():
    olcer = AgizOlcer(_ayar())
    olcer.guncelle(2.0, True, 0.1)
    with pytest.raises(ValueError):
        olcer.guncelle(1.5, True, 0.1)
