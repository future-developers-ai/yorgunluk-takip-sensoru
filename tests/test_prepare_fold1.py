"""Fold1 teslim kontrolü: eksik kareli tablo kabul edilmez, çıktı doğrulanır."""

import json

import numpy as np
import pandas as pd

from contracts import FaceObs
from scripts import prepare_fold1
from scripts.extract import satir
from src.sozlesme import BLENDSHAPE_ADLARI, SUTUNLAR


def tablo():
    obs = FaceObs(
        yuz_var=True,
        blendshapes=dict.fromkeys(BLENDSHAPE_ADLARI, 0.1),
        transformation_matrix=np.eye(4),
        parlaklik=100,
    )
    return pd.DataFrame([satir(obs, 0), satir(obs, 0.1)], columns=SUTUNLAR)


def test_dogru_kare_sayisi_yazilir_ve_raporlanir(tmp_path, monkeypatch):
    monkeypatch.setattr(prepare_fold1, "isle", lambda _: tablo())
    hedef = tmp_path / "video.parquet"
    rapor = tmp_path / "durum.json"
    sonuc = prepare_fold1.isci("video.mov", str(hedef), 2, str(rapor))
    assert sonuc["durum"] == "dogrulandi"
    assert len(pd.read_parquet(hedef)) == 2
    assert json.loads(rapor.read_text(encoding="utf-8"))["parquet_satir_sayisi"] == 2


def test_eksik_kareli_cikti_teslim_edilmez(tmp_path, monkeypatch):
    monkeypatch.setattr(prepare_fold1, "isle", lambda _: tablo())
    hedef = tmp_path / "video.parquet"
    sonuc = prepare_fold1.isci("video.mov", str(hedef), 3, str(tmp_path / "durum.json"))
    assert sonuc["durum"] == "hata"
    assert "eşit değil" in sonuc["hata"]
    assert not hedef.exists()


def test_varolan_cikti_dogrulanarak_kullanilir(tmp_path, monkeypatch):
    def yeniden_isleme(_):
        raise AssertionError("Geçerli çıktı tekrar işlenmemeli")

    monkeypatch.setattr(prepare_fold1, "isle", yeniden_isleme)
    hedef = tmp_path / "video.parquet"
    tablo().to_parquet(hedef, index=False)
    sonuc = prepare_fold1.isci("video.mov", str(hedef), 2, str(tmp_path / "durum.json"))
    assert sonuc["durum"] == "dogrulandi" and sonuc["zaten_vardi"]


def test_varolan_eksik_cikti_basarili_sayilmaz(tmp_path):
    hedef = tmp_path / "video.parquet"
    tablo().to_parquet(hedef, index=False)
    sonuc = prepare_fold1.isci("video.mov", str(hedef), 3, str(tmp_path / "durum.json"))
    assert sonuc["durum"] == "hata"
