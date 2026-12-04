"""G5 seçim ve veri sınırları; gerçek veri kullanılmaz."""

from dataclasses import replace

import pytest

from contracts import Features
from eval import toplu
from features.head import BasOlcumu
from scripts.g5_goz import eye_guncelle, manifest, sec, varyantlari_uret


def aday(s, p, alarm, yakalama, ayrim):
    return {
        "uzun_kapanma_s": s,
        "perclos_esik": p,
        "metrikler": {
            "yanlis_alarm_10dk": alarm,
            "uykulu_yakalama": yakalama,
            "kisi_ici_ayrim": ayrim,
        },
    }


def test_iki_esik_icin_ucer_deger_dokuz_kombinasyon():
    assert len(varyantlari_uret([1, 1.5, 2], [0.05, 0.10, 0.15])) == 9


@pytest.mark.parametrize(
    "sureler,oranlar",
    [
        ([1, 2], [0.1, 0.2, 0.3]),
        ([1, 2, 3], [0.1, 0.1, 0.2]),
        ([1, 2, float("nan")], [0.1, 0.2, 0.3]),
        ([1, 2, 3], [0.1, 0.2, 2]),
    ],
)
def test_gecersiz_deneme_degerleri(sureler, oranlar):
    with pytest.raises(ValueError):
        varyantlari_uret(sureler, oranlar)


def test_alarm_sinirini_asan_en_yuksek_yakalama_secilmez():
    iyi = aday(1.5, 0.15, 0.2, 0.8, 0.8)
    assert sec([aday(1, 0.05, 2, 1, 1), iyi]) == iyi


def test_esit_sonuclarda_baslangica_yakin_esik_korunur():
    taban = aday(1.5, 0.15, 0, 0.8, 0.8)
    assert sec([aday(1, 0.05, 0, 0.8, 0.8), taban]) == taban


def test_hicbir_aday_alarm_hedefine_uymuyorsa_secim_yok():
    with pytest.raises(ValueError, match="Hiçbir aday"):
        sec([aday(1, 0.05, 2, 0.9, 0.9)])


def test_goz_ayari_yazimi_diger_bolumleri_degistirmez(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text(
        "[eye]\nuzun_kapanma_s = 1.5\nperclos_esik = 0.15\n"
        "[karar]\ngiris_s = 1.5\n[head]\npitch_hiz_esik = 10\n",
        encoding="utf-8",
    )
    eye_guncelle(p, {"uzun_kapanma_s": 1, "perclos_esik": 0.1})
    assert "[karar]\ngiris_s = 1.5\n[head]\npitch_hiz_esik = 10\n" in p.read_text(encoding="utf-8")


def test_eksik_veya_yanlis_fold_gercek_veri_acilmadan_reddedilir(tmp_path):
    (tmp_path / "F4_kisi37_0.parquet").write_bytes(b"acilmayacak")
    with pytest.raises(ValueError, match="Fold1"):
        manifest(tmp_path, 1, {1}, tmp_path / "yok.csv")


def test_toplu_hatta_bas_dusmesi_de_kullanilir():
    ayar = toplu.ayarlari_oku()
    f = Features(1, True, goz_kapali_skor=0.9, perclos=0, kapali_sure_s=0, parlaklik=120)
    b = BasOlcumu(1, True, pitch_deg=25, pitch_hizi_deg_s=30, kalibre_mi=True)
    assert [s.ad for s in toplu.isaretleri_uret(f, None, ayar, b)] == ["bas_dusmesi"]
    assert toplu.isaretleri_uret(replace(f, goz_kapali_skor=0.1), None, ayar, b) == []


def test_parcali_video_etiketlerinde_toplam_sure_kullanilir(tmp_path, monkeypatch):
    import pandas as pd

    for sinif in (0, 5, 10):
        (tmp_path / f"F3_kisi32_{sinif}.parquet").write_bytes(b"sahte")
    labels = tmp_path / "labels.csv"
    pd.DataFrame(
        [
            {"katilimci": 32, "sinif": 0, "video": "0.mp4", "sure_sn": 10},
            {"katilimci": 32, "sinif": 5, "video": "5.mp4", "sure_sn": 10},
            {"katilimci": 32, "sinif": 10, "video": "10_1.mp4", "sure_sn": 6},
            {"katilimci": 32, "sinif": 10, "video": "10_2.mp4", "sure_sn": 4},
        ]
    ).to_csv(labels, index=False)
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: pd.DataFrame({"t_s": [0.0, 10.0]}))
    sonuc = manifest(tmp_path, 3, {32}, labels)
    assert next(x for x in sonuc if x["name"].endswith("_10.parquet"))["kaynak_parcalari"] == 2
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: pd.DataFrame({"t_s": [0.0, 6.0]}))
    with pytest.raises(ValueError, match="Süre"):
        manifest(tmp_path, 3, {32}, labels)
