"""Toplu çalıştırıcı testleri: sentetik parquet, gerçek video ya da veri yok."""

import json

import numpy as np
import pandas as pd

from eval import toplu
from eval.olcutler import olcutler
from src.sozlesme import BLENDSHAPE_ADLARI, MATRIS_SUTUNLARI, SUTUNLAR


def sentetik(sure_s: float, kaynak_fps: float = 30.0, kapali: tuple[float, float] | None = None):
    """Sözleşmeye uygun tablo: gözler açık (0.1), isteğe bağlı aralıkta kapalı (0.95)."""
    n = int(sure_s * kaynak_fps)
    t = np.arange(n) / kaynak_fps
    veri = {"t_s": t, "yuz_var": np.ones(n, dtype=bool), "parlaklik": np.full(n, 120.0)}
    for ad in BLENDSHAPE_ADLARI:
        veri[ad] = np.zeros(n)
    skor = np.full(n, 0.1)
    if kapali is not None:
        skor[(t >= kapali[0]) & (t < kapali[1])] = 0.95
    veri["eyeBlinkLeft"] = skor
    veri["eyeBlinkRight"] = skor.copy()
    for i in range(4):
        for j in range(4):
            veri[f"m{i}{j}"] = np.full(n, 1.0 if i == j else 0.0)
    return pd.DataFrame(veri)[SUTUNLAR]


def yaz(klasor, kisi: int, sinif: int, df: pd.DataFrame):
    df.to_parquet(klasor / f"F1_kisi{kisi:02d}_{sinif}.parquet")


def test_matris_sutunlari_sozlesmeyle_ayni():
    assert len(MATRIS_SUTUNLARI) == 16


def test_yeniden_ornekleme_15_fps_yarisini_tutar():
    kucuk = toplu.yeniden_ornekle(sentetik(10.0, 30.0), 15.0)
    assert 149 <= len(kucuk) <= 151
    aralik = np.diff(kucuk["t_s"].to_numpy())
    assert aralik.min() > 0
    assert abs(aralik.mean() - 1 / 15) < 0.005


def test_yeniden_ornekleme_dusuk_fps_kare_atmaz():
    df = sentetik(10.0, 12.0)
    assert len(toplu.yeniden_ornekle(df, 15.0)) == len(df)


def test_sinif0_ilk_60_saniye_olcume_katilmaz(tmp_path):
    yaz(tmp_path, 1, 0, sentetik(90.0))
    sonuc, _, sorun = toplu.calistir(tmp_path, {1}, toplu.ayarlari_oku())
    assert not sorun
    video = sonuc[0]
    assert video.kayitlar[0]["t_s"] >= 60.0 - 1e-6
    assert video.sure_s < 31.0


def test_uykulu_video_yorgun_uyari_uretir_uyanik_video_uretmez(tmp_path):
    yaz(tmp_path, 1, 0, sentetik(90.0))
    yaz(tmp_path, 1, 10, sentetik(30.0, kapali=(10.0, 20.0)))
    sonuc, _, sorun = toplu.calistir(tmp_path, {1}, toplu.ayarlari_oku())
    assert not sorun
    m = olcutler(sonuc)
    assert m["uykulu_yakalama"] == 1.0
    assert m["yanlis_alarm_10dk"] == 0.0
    assert m["kisi_ici_ayrim"] == 1.0
    uykulu = next(v for v in sonuc if v.sinif == 10)
    assert any(k["durum"] == "yorgun" and k["uyari"] for k in uykulu.kayitlar)


def test_kalibrasyonsuz_video_atlanir(tmp_path):
    yaz(tmp_path, 1, 10, sentetik(30.0))
    sonuc, _, sorun = toplu.calistir(tmp_path, {1}, toplu.ayarlari_oku())
    assert sonuc == []
    assert "kalibrasyon" in sorun[0]["neden"]


def test_bozuk_parquet_digerlerini_durdurmaz(tmp_path):
    kotu = sentetik(30.0).drop(columns=["jawOpen"])
    yaz(tmp_path, 2, 0, kotu)
    yaz(tmp_path, 1, 0, sentetik(90.0))
    sonuc, _, sorun = toplu.calistir(tmp_path, {1, 2}, toplu.ayarlari_oku())
    assert [v.katilimci for v in sonuc] == [1]
    assert sorun[0]["video"].startswith("F1_kisi02")


def test_onay_ifadesi():
    assert toplu.onay_al("ayar", lambda _: "")
    dogru = toplu.ONAY_IFADELERI["test"]
    assert toplu.onay_al("test", lambda _: dogru)
    assert not toplu.onay_al("test", lambda _: "evet")
    assert not toplu.onay_al("kontrol", lambda _: toplu.ONAY_IFADELERI["test"])


def test_test_bolmesi_etkilesimsiz_reddedilir(tmp_path):
    assert toplu.main(["--split", "test", "--parquet", str(tmp_path), "--cikti", str(tmp_path)]) == 2


def test_test_bolmesi_ikinci_kez_reddedilir(tmp_path):
    (tmp_path / "calistirmalar.log").write_text(json.dumps({"split": "test"}) + "\n", encoding="utf-8")
    argv = ["--split", "test", "--parquet", str(tmp_path), "--cikti", str(tmp_path)]
    assert toplu.main(argv, girdi=lambda _: toplu.ONAY_IFADELERI["test"]) == 2


def test_ayar_bolmesi_cikti_yazar(tmp_path):
    veri = tmp_path / "veri"
    veri.mkdir()
    yaz(veri, 1, 0, sentetik(90.0))
    yaz(veri, 1, 10, sentetik(30.0, kapali=(10.0, 20.0)))
    cikti = tmp_path / "cikti"
    assert toplu.main(["--split", "ayar", "--parquet", str(veri), "--cikti", str(cikti)]) == 0
    assert (cikti / "ayar" / "F1_kisi01_10.jsonl").exists()
    assert (cikti / "ayar" / "meta.json").exists()
    assert (cikti / "calistirmalar.log").exists()
