"""yorgunluk/config.py birim testleri."""

from pathlib import Path

import pytest

from yorgunluk.config import (
    CONFIG,
    AgizAyari,
    UyariAyari,
    agiz_ayari_oku,
    ayar_oku,
    bolum_oku,
    uyari_ayari_oku,
)


def test_repo_config_okunur():
    ayarlar = ayar_oku(CONFIG)
    assert ayarlar.mouth.pencere_dk == 3.0
    assert ayarlar.mouth.sik_esneme_esik == 2
    assert ayarlar.uyari.bekleme_s > 0
    assert ayarlar.visibility.parlaklik_esik == 40


def test_eksik_bolum_anlasilir_hata_verir(tmp_path: Path):
    yol = tmp_path / "config.toml"
    yol.write_text("[visibility]\nyuz_kayip_s = 1.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\[mouth\].*eksik"):
        agiz_ayari_oku(yol)


def test_eksik_alan_anlasilir_hata_verir(tmp_path: Path):
    yol = tmp_path / "config.toml"
    yol.write_text(
        "[mouth]\njaw_esik = 0.5\nmin_sure_s = 1.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"\[mouth\].*pencere_dk.*sik_esneme_esik"):
        agiz_ayari_oku(yol)


def test_uyari_eksik_alan_hata_verir(tmp_path: Path):
    yol = tmp_path / "config.toml"
    yol.write_text("[uyari]\nbekleme_s = 5.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\[uyari\].*json_periyot_s"):
        uyari_ayari_oku(yol)


def test_olmayan_dosya_hata_verir(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Ayar dosyası bulunamadı"):
        bolum_oku("mouth", AgizAyari, tmp_path / "yok.toml")


@pytest.mark.parametrize(
    ("sinif", "degerler"),
    [
        (AgizAyari, dict(jaw_esik=1.2, min_sure_s=1.0, pencere_dk=3.0, sik_esneme_esik=2)),
        (AgizAyari, dict(jaw_esik=0.5, min_sure_s=0.0, pencere_dk=3.0, sik_esneme_esik=2)),
        (AgizAyari, dict(jaw_esik=0.5, min_sure_s=1.0, pencere_dk=3.0, sik_esneme_esik=0)),
        (UyariAyari, dict(bekleme_s=-1.0, json_periyot_s=1.0)),
        (UyariAyari, dict(bekleme_s=5.0, json_periyot_s=0.0)),
    ],
)
def test_gecersiz_ayar_degerleri_reddedilir(sinif, degerler):
    with pytest.raises(ValueError):
        sinif(**degerler)
