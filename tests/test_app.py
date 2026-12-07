"""capture/source.py, app/main.py ve app/perf.py testleri (ClickUp G4)."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.main import CanliSistem, calistir
from app.output import PANEL_ALANLARI
from app.perf import hiz_olc, tablo_yaz
from capture.source import KareKaynagi, kaynak_coz
from contracts import FaceObs


def _ornek_video_olustur(yol: Path, kare_sayisi: int = 12, fps: float = 30.0) -> Path:
    writer = cv2.VideoWriter(
        str(yol), cv2.VideoWriter_fourcc(*"mp4v"), fps, (160, 120)
    )
    assert writer.isOpened()
    for i in range(kare_sayisi):
        kare = np.full((120, 160, 3), 100 + (i % 20), dtype=np.uint8)
        writer.write(kare)
    writer.release()
    return yol


def test_kaynak_coz_webcam_ve_dosya():
    assert kaynak_coz("0") == 0
    assert kaynak_coz(1) == 1
    assert kaynak_coz("ornek.mp4") == Path("ornek.mp4")


def test_kare_kaynagi_videodan_artan_zamanla_okur(tmp_path):
    video = _ornek_video_olustur(tmp_path / "test.mp4", kare_sayisi=10)
    with KareKaynagi(video) as kaynak:
        kareler = list(kaynak)
    assert len(kareler) == 10
    zamanlar = [k.t_s for k in kareler]
    assert all(b > a for a, b in zip(zamanlar, zamanlar[1:]))
    assert kareler[0].goruntu.shape == (120, 160, 3)


def test_canli_sistem_kalibrasyon_ve_json_uretir(tmp_path):
    jsonl = tmp_path / "panel.jsonl"
    with open(jsonl, "w", encoding="utf-8") as akis:
        sistem = CanliSistem(kalibrasyon_s=2.0, akis=akis, ses_etkin=False)
        ilk = sistem.obs_isle(FaceObs(timestamp_ms=0, yuz_var=True, jaw_open=0.05, parlaklik=120.0))
        son = sistem.obs_isle(
            FaceObs(timestamp_ms=3000, yuz_var=True, jaw_open=0.05, parlaklik=120.0)
        )
        sistem.obs_isle(FaceObs(timestamp_ms=4000, yuz_var=True, jaw_open=0.05, parlaklik=10.0))
        karanlik = sistem.obs_isle(
            FaceObs(timestamp_ms=6000, yuz_var=True, jaw_open=0.05, parlaklik=10.0)
        )

    assert ilk.kalibre_mi is False
    assert ilk.kalan_kalibrasyon_s == pytest.approx(2.0)
    assert son.kalibre_mi is True
    assert son.karar.durum == "uyanik"
    assert karanlik.karar.durum == "belirsiz"

    satirlar = [json.loads(s) for s in jsonl.read_text(encoding="utf-8").splitlines()]
    assert len(satirlar) >= 2
    for kayit in satirlar:
        assert set(kayit.keys()) == set(PANEL_ALANLARI)


def test_canli_sistem_uzun_goz_kapanmasi_yorgun_uretir():
    sistem = CanliSistem(kalibrasyon_s=1.0, ses_etkin=False)
    for ms in (0, 500, 1100):
        sistem.obs_isle(
            FaceObs(
                timestamp_ms=ms,
                yuz_var=True,
                eye_blink_left=0.05,
                eye_blink_right=0.05,
                jaw_open=0.05,
                parlaklik=120.0,
            )
        )
    # Gözler 3.5 sn kapalı (uzun_kapanma > 1.0s + histerezis giris_s >= 1.5s)
    son = None
    for ms in range(1500, 5500, 500):
        son = sistem.obs_isle(
            FaceObs(
                timestamp_ms=ms,
                yuz_var=True,
                eye_blink_left=0.90,
                eye_blink_right=0.90,
                jaw_open=0.05,
                parlaklik=120.0,
            )
        )
    assert son is not None
    assert son.karar.durum == "yorgun"
    assert "goz_kapali" in son.karar.neden
    assert son.cizim is not None
    assert son.cizim.ses_aktif is True


def test_esneme_sesli_alarm_vermez_hafif_uykulu_kalir():
    sistem = CanliSistem(kalibrasyon_s=0.5, ses_etkin=False)
    for ms in (0, 600):
        sistem.obs_isle(
            FaceObs(
                timestamp_ms=ms,
                yuz_var=True,
                eye_blink_left=0.05,
                eye_blink_right=0.05,
                jaw_open=0.05,
                parlaklik=120.0,
            )
        )
    # 2 esneme (her biri > 1 sn)
    son = None
    for ms in (1000, 1600, 2200, 2600, 3200, 3800, 4400, 6000):
        jaw = 0.8 if ms in (1000, 1600, 2200, 3200, 3800, 4400) else 0.05
        son = sistem.obs_isle(
            FaceObs(
                timestamp_ms=ms,
                yuz_var=True,
                eye_blink_left=0.05,
                eye_blink_right=0.05,
                jaw_open=jaw,
                parlaklik=120.0,
            )
        )
    assert son is not None
    assert son.karar.durum == "hafif_uykulu"
    assert son.cizim is not None
    assert son.cizim.ses_aktif is False


def test_calistir_video_dosyasindan_jsonl_olusturur(tmp_path):
    video = _ornek_video_olustur(tmp_path / "mini.mp4", kare_sayisi=6)
    cikti = tmp_path / "out.jsonl"
    adet = calistir(source=video, cikti_jsonl=cikti, kalibrasyon_s=0.0, ekransiz=True)
    assert adet == 6
    assert cikti.exists()
    satirlar = cikti.read_text(encoding="utf-8").splitlines()
    assert len(satirlar) >= 1
    assert set(json.loads(satirlar[0]).keys()) == set(PANEL_ALANLARI)


def test_hiz_olc_ve_tablo_yaz():
    sonuc = hiz_olc(source=None, kare_sayisi=10, cozunurluk=(160, 120))
    assert sonuc.kare_sayisi == 10
    assert sonuc.fps > 0
    assert sonuc.ort_ms > 0
    tablo = tablo_yaz(sonuc)
    assert "Hız (FPS)" in tablo
    assert "İşlemci" in tablo
