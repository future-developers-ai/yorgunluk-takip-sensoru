"""İki seviyeli uyarı mantığı (ClickUp G4).

Karar akışını (`Decision`) ekrandan ve ses donanımından bağımsız olarak
değerlendirir:
- `hafif_uykulu` → yalnızca ekranda yazı (`seviye="yazi"`, `ses=False`)
- `yorgun`       → ekranda yazı ve kısa bir ses (`seviye="ses"`, `ses=True`)
- `uyanik` / `belirsiz` → uyarı yok

Aynı seviyedeki uyarı, `config.toml` içindeki `[uyari].bekleme_s` süresi
dolmadan tekrar üretilmez.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from contracts import Decision
from src.sozlesme import DURUMLAR, UYARILAR
from yorgunluk.config import UyariAyari, uyari_ayari_oku

UyariSeviyesi = Literal["yok", "yazi", "ses"]

_DURUM_SEVIYE: dict[str, UyariSeviyesi] = {
    "uyanik": "yok",
    "belirsiz": "yok",
    "hafif_uykulu": "yazi",
    "yorgun": "ses",
}

_SEVIYE_MESAJ: dict[str, str] = {
    "yazi": "DİKKAT: Hafif uykululuk belirtisi algılandı.",
    "ses": "UYARI: Operatör yorgun! Lütfen mola verin.",
}


@dataclass(frozen=True)
class Uyari:
    """Üretilen tek bir uyarı olayı."""

    t_s: float  # saniye
    durum: str  # DURUMLAR listesinden
    seviye: UyariSeviyesi  # "yazi" veya "ses"
    mesaj: str  # ekranda gösterilecek metin
    neden: str  # karardaki gerekçe
    ses: bool  # kısa ses çalınacak mı?

    def __post_init__(self) -> None:
        if self.durum not in DURUMLAR:
            raise ValueError(f"Geçersiz durum: {self.durum}")
        if self.seviye not in UYARILAR or self.seviye == "yok":
            raise ValueError(f"Uyari seviyesi 'yazi' veya 'ses' olmalı: {self.seviye}")


def uyari_seviyesi(durum: str) -> UyariSeviyesi:
    """Karar durumuna karşılık gelen uyarı seviyesini döndürür."""
    if durum not in _DURUM_SEVIYE:
        raise ValueError(f"Geçersiz durum: {durum}")
    return _DURUM_SEVIYE[durum]


class UyariYoneticisi:
    """Zaman sıralı kararları alır ve bekleme süresine göre uyarı üretir."""

    def __init__(self, ayar: UyariAyari | None = None) -> None:
        self.ayar = ayar if ayar is not None else uyari_ayari_oku()
        self._son_t: float | None = None
        self._son_uyari_t: dict[str, float] = {}

    def degerlendir(self, karar: Decision) -> Uyari | None:
        """Tek bir kararı değerlendirir; yeni uyarı varsa Uyari, yoksa None döner."""
        if self._son_t is not None and karar.t_s < self._son_t:
            raise ValueError(f"Zaman geri gitti: {self._son_t} -> {karar.t_s}")
        self._son_t = karar.t_s

        seviye = uyari_seviyesi(karar.durum)
        if seviye == "yok":
            return None

        onceki = self._son_uyari_t.get(seviye)
        if onceki is not None and (karar.t_s - onceki) < self.ayar.bekleme_s - 1e-9:
            return None

        self._son_uyari_t[seviye] = karar.t_s
        return Uyari(
            t_s=karar.t_s,
            durum=karar.durum,
            seviye=seviye,
            mesaj=_SEVIYE_MESAJ[seviye],
            neden=karar.neden,
            ses=(seviye == "ses"),
        )


def uyarilari_uret(
    kararlar: Iterable[Decision],
    ayar: UyariAyari | None = None,
) -> list[Uyari]:
    """Ekrandan bağımsız toplu uyarı fonksiyonu (toplu ölçümde kullanılır)."""
    yonetici = UyariYoneticisi(ayar)
    sonuc: list[Uyari] = []
    for karar in kararlar:
        uyari = yonetici.degerlendir(karar)
        if uyari is not None:
            sonuc.append(uyari)
    return sonuc


def ses_cal(frekans_hz: int = 880, sure_ms: int = 250) -> bool:
    """Canlı sistemde kısa uyarı sesi çalar; ses donanımı yoksa sessizce False döner."""
    try:
        import winsound

        winsound.Beep(frekans_hz, sure_ms)
        return True
    except Exception:  # noqa: BLE001  Linux/CI veya sessiz ortamda çökmesin
        return False
