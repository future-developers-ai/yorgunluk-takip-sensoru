import threading

import pytest

from app.ses import BasEgimiKurali, NabizSesi, SesAyari


def _ayar(**degisim) -> SesAyari:
    temel = dict(
        pitch_esik_derece=10.0,
        roll_esik_derece=8.0,
        bas_sure_s=1.0,
        tutma_s=5.0,
        vurus_ms=20,
        ara_ms=10,
    )
    temel.update(degisim)
    return SesAyari(**temel)


def test_pitch_esik_ustunde_bir_saniye_kalinca_tetiklenir():
    kural = BasEgimiKurali(_ayar())
    assert not kural.guncelle(0.0, 12.0, 0.0)
    assert not kural.guncelle(0.5, 12.0, 0.0)
    assert kural.guncelle(1.0, 12.0, 0.0)


def test_roll_sag_ve_sol_ayni_sekilde_tetikler():
    for isaret in (+1, -1):
        kural = BasEgimiKurali(_ayar())
        kural.guncelle(0.0, 0.0, isaret * 9.0)
        assert kural.guncelle(1.2, 0.0, isaret * 9.0)


def test_esigin_altina_inince_sure_sifirlanir():
    kural = BasEgimiKurali(_ayar())
    kural.guncelle(0.0, 12.0, 0.0)
    assert not kural.guncelle(0.8, 5.0, 0.0)  # eşiğin altı: süre sıfırlanır
    assert not kural.guncelle(1.2, 12.0, 0.0)  # yeniden başladı
    assert kural.guncelle(2.3, 12.0, 0.0)


def test_olculemeyen_aci_tetiklemez_ve_sureyi_sifirlar():
    kural = BasEgimiKurali(_ayar())
    kural.guncelle(0.0, 12.0, None)
    assert not kural.guncelle(2.0, None, None)
    assert not kural.guncelle(2.5, 12.0, None)


def test_ayar_gecersiz_degeri_reddeder():
    with pytest.raises(ValueError):
        _ayar(pitch_esik_derece=0.0)
    with pytest.raises(ValueError):
        _ayar(ara_ms=0)


def test_nabiz_tutma_suresi_boyunca_aktif_kalir():
    simdi = [100.0]
    nabiz = NabizSesi(_ayar(), bip=lambda f, s: True, saat=lambda: simdi[0])
    assert not nabiz.aktif_mi()
    nabiz.tetikle()
    try:
        assert nabiz.aktif_mi()
        simdi[0] += 4.9
        assert nabiz.aktif_mi()
        simdi[0] += 0.2
        assert not nabiz.aktif_mi()
    finally:
        nabiz.kapat()


def test_nabiz_aktifken_tekrar_tekrar_bip_calar():
    bipler: list[tuple[int, int]] = []
    yeterli = threading.Event()

    def bip(frekans: int, sure: int) -> bool:
        bipler.append((frekans, sure))
        if len(bipler) >= 3:
            yeterli.set()
        return True

    nabiz = NabizSesi(_ayar(), bip=bip)
    nabiz.tetikle()
    try:
        assert yeterli.wait(timeout=2.0)
    finally:
        nabiz.kapat()
    assert all(sure == 20 for _, sure in bipler)
