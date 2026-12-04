"""Başarı hedefleri tablosu: ölçüt değeri, hedef ve geçti/kaldı."""

# anahtar: (görünen ad, yön, hedef). Yön None ise ölçüt yalnızca raporlanır.
HEDEFLER: dict[str, tuple[str, str | None, float | None]] = {
    "yanlis_alarm_10dk": ("Yanlış alarm (10 dk başına)", "<=", 1.0),
    "uykulu_yakalama": ("Uykulu video yakalama", ">=", 0.80),
    "kisi_ici_ayrim": ("Kişi içi ayrım (10 > 0 yorgun süre)", ">=", 0.80),
    "kisi_ici_siralama": ("Kişi içi sıralama (0 < 5 < 10)", None, None),
    "belirsiz_orani": ("Belirsiz oranı", None, None),
}


def _deger(anahtar: str, deger: float | None) -> str:
    if deger is None:
        return "hesaplanamadı"
    if anahtar == "yanlis_alarm_10dk":
        return f"{deger:.2f}"
    return f"{deger:.1%}"


def gecti_mi(anahtar: str, deger: float | None) -> bool | None:
    """Hedefi olmayan ya da hesaplanamayan ölçütte None."""
    _, yon, hedef = HEDEFLER[anahtar]
    if yon is None or deger is None:
        return None
    return deger <= hedef if yon == "<=" else deger >= hedef


def tablo(metrikler: dict[str, float | None]) -> str:
    """Ölçütleri hedefleriyle yan yana, düz metin tablo olarak döndürür."""
    satirlar = [f"{'Ölçüt':<40} {'Değer':>14} {'Hedef':>9}  Sonuç"]
    for anahtar, (ad, yon, hedef) in HEDEFLER.items():
        deger = metrikler.get(anahtar)
        hedef_metni = "raporlanır" if yon is None else f"{yon} {hedef:g}"
        sonuc = {True: "geçti", False: "KALDI", None: "-"}[gecti_mi(anahtar, deger)]
        satirlar.append(f"{ad:<40} {_deger(anahtar, deger):>14} {hedef_metni:>9}  {sonuc}")
    return "\n".join(satirlar)
