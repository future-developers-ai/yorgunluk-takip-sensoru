from pathlib import Path

import pandas as pd

from eval.etiketler import capraz_kontrol, etiketleri_oku


def _csv(klasor: Path, ad: str, satirlar: list[tuple]) -> None:
    pd.DataFrame(satirlar, columns=["katilimci", "video", "sinif", "sure_sn", "fps"]).to_csv(
        klasor / ad, index=False
    )


def _parquet(klasor: Path, ad: str, sure: float) -> None:
    pd.DataFrame({"t_s": [0.0, sure / 2, sure]}).to_parquet(klasor / ad)


def _klasorler(tmp_path: Path) -> tuple[Path, Path]:
    """(parquet klasörü, etiket klasörü) — ikisi de yeni ve boş."""
    veri, etiket = tmp_path / "veri", tmp_path / "etiket"
    veri.mkdir()
    etiket.mkdir()
    return veri, etiket


def test_etiketleri_oku_karisik_uzanti(tmp_path):
    _csv(
        tmp_path,
        "Fold1.csv",
        [(1, "01/0.mov", 0, 100.0, 30.0), (1, "5.MOV", 5, 90.0, 30.0), (1, "10.m4v", 10, 80.0, 25.0)],
    )
    e = etiketleri_oku(tmp_path)
    assert set(e) == {(1, 0), (1, 5), (1, 10)}
    assert e[(1, 10)] == {"sure_sn": 80.0, "fps": 25.0, "video": "10.m4v"}


def test_etiketleri_oku_parcali_video(tmp_path):
    _csv(tmp_path, "Fold3.csv", [(32, "10_1.mp4", 10, 50.0, 30.0), (32, "10_2.mp4", 10, 40.0, 30.0)])
    e = etiketleri_oku(tmp_path)
    assert list(e) == [(32, 10)]
    assert e[(32, 10)]["video"] == "10_1.mp4"


def test_etiketleri_oku_donus_csv_atlanir(tmp_path):
    pd.DataFrame({"katilimci": [1], "video": ["0.mp4"], "derece": [90]}).to_csv(
        tmp_path / "donus.csv", index=False
    )
    assert etiketleri_oku(tmp_path) == {}


def test_capraz_kontrol_temiz(tmp_path):
    veri, etiket = _klasorler(tmp_path)
    _csv(etiket, "Fold1.csv", [(1, "0.mp4", 0, 100.0, 30.0)])
    _parquet(veri, "F1_kisi01_0.parquet", 101.0)
    assert capraz_kontrol(veri, etiket) == []


def test_capraz_kontrol_etiketsiz_parquet(tmp_path):
    veri, etiket = _klasorler(tmp_path)
    _csv(etiket, "Fold1.csv", [(1, "0.mp4", 0, 100.0, 30.0)])
    _parquet(veri, "F1_kisi01_0.parquet", 100.0)
    _parquet(veri, "F1_kisi02_5.parquet", 100.0)
    s = capraz_kontrol(veri, etiket)
    assert len(s) == 1 and "F1_kisi02_5.parquet" in s[0] and "etiket satiri yok" in s[0]


def test_capraz_kontrol_parquetsiz_etiket(tmp_path):
    veri, etiket = _klasorler(tmp_path)
    _csv(etiket, "Fold1.csv", [(1, "0.mp4", 0, 100.0, 30.0), (1, "5.mp4", 5, 100.0, 30.0)])
    _parquet(veri, "F1_kisi01_0.parquet", 100.0)
    s = capraz_kontrol(veri, etiket)
    assert len(s) == 1 and "parquet yok" in s[0] and "5.mp4" in s[0]


def test_capraz_kontrol_sure_farki(tmp_path):
    veri, etiket = _klasorler(tmp_path)
    _csv(
        etiket,
        "Fold1.csv",
        [(1, "0.mp4", 0, 100.0, 30.0), (2, "0.mp4", 0, 1000.0, 30.0), (3, "0.mp4", 0, 1000.0, 30.0)],
    )
    _parquet(veri, "F1_kisi01_0.parquet", 110.0)  # 10 sn ve %10 -> sorun
    _parquet(veri, "F1_kisi02_0.parquet", 1015.0)  # 15 sn ama %1.5 -> tamam
    _parquet(veri, "F1_kisi03_0.parquet", 1030.0)  # 30 sn ve %3 -> sorun
    s = capraz_kontrol(veri, etiket)
    assert len(s) == 2
    assert any("kisi01" in x for x in s) and any("kisi03" in x for x in s)
