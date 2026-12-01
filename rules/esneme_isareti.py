"""Esneme işareti kuralı (ClickUp G3).

Ağız ölçümünden `sik_esneme` (zayıf) işaretini üretir. Bu modül yorgunluk
kararı vermez; yalnızca işaret döndürür. Tüm eşikler `config.toml` içinden
okunur, kodda sabit sayı yoktur.
"""

from contracts import Features, Isaret
from yorgunluk.config import (
    AgizAyari,
    VisibilityAyari,
    agiz_ayari_oku,
    bolum_oku,
)


def esneme_isareti(
    ozellikler: Features | None,
    agiz_ayari: AgizAyari | None = None,
    gorunurluk_ayari: VisibilityAyari | None = None,
) -> Isaret | None:
    """Son N dakikadaki esneme sayısına göre `sik_esneme` işareti üretir.

    Yüz görünmüyorsa, görüntü karanlıksa veya esneme sayısı eşik altındaysa
    None döndürür.
    """
    if ozellikler is None or not ozellikler.yuz_var:
        return None

    agiz = agiz_ayari if agiz_ayari is not None else agiz_ayari_oku()
    vis = (
        gorunurluk_ayari
        if gorunurluk_ayari is not None
        else bolum_oku("visibility", VisibilityAyari)
    )

    if ozellikler.parlaklik is not None and ozellikler.parlaklik < vis.parlaklik_esik:
        return None

    if ozellikler.esneme_sayisi is None:
        return None

    if ozellikler.esneme_sayisi >= agiz.sik_esneme_esik:
        neden = f"esneme_{ozellikler.esneme_sayisi}_{agiz.pencere_dk:g}dk"
        return Isaret(
            ad="sik_esneme",
            guc="zayif",
            t_s=ozellikler.t_s,
            neden=neden,
        )

    return None
