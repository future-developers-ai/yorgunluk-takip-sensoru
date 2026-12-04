"""Canlı sistemde nabız gibi tekrarlayan uyarı sesi ve baş eğimi kuralı.

* `BasEgimiKurali`: baş öne ya da yana eşiği aşıp `bas_sure_s` boyunca kesintisiz
  kalırsa tetiklenir. Göz kapanması ve eğilme hızı aranmaz.
* `NabizSesi`: tetiklendikten sonra `tutma_s` boyunca `vurus_ms` bip, `ara_ms`
  sessizlik şeklinde tekrar eder; yeni tetikleme süreyi yeniler. Ses ayrı bir
  iş parçacığında çalar, kare döngüsünü bloke etmez.

Eşikler `config.toml` içindeki `[ses]` bölümündedir.
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import threading
import time

from yorgunluk.config import CONFIG, bolum_oku

BIP_FREKANS_HZ = 880


@dataclass(frozen=True)
class SesAyari:
    pitch_esik_derece: float  # öne eğilme eşiği, derece
    roll_esik_derece: float  # yana yatma eşiği (mutlak değer), derece
    bas_sure_s: float  # eşiğin kesintisiz aşılması gereken süre, saniye
    tutma_s: float  # son tetiklemeden sonra ses ne kadar sürer, saniye
    vurus_ms: int  # tek bip süresi
    ara_ms: int  # bipler arası sessizlik

    def __post_init__(self) -> None:
        for ad in ("pitch_esik_derece", "roll_esik_derece", "bas_sure_s", "tutma_s"):
            deger = getattr(self, ad)
            if not isfinite(deger) or deger <= 0:
                raise ValueError(f"[ses].{ad} sonlu ve pozitif olmalı")
        for ad in ("vurus_ms", "ara_ms"):
            if getattr(self, ad) <= 0:
                raise ValueError(f"[ses].{ad} pozitif olmalı")


def ses_ayari_oku(yol: Path = CONFIG) -> SesAyari:
    return bolum_oku("ses", SesAyari, yol)


class BasEgimiKurali:
    """Baş eğimi (öne ya da yana) eşik üstünde yeterince uzun kaldı mı?"""

    def __init__(self, ayar: SesAyari) -> None:
        self.ayar = ayar
        self._pitch_basla: float | None = None
        self._roll_basla: float | None = None

    def guncelle(self, t_s: float, pitch_deg: float | None, roll_deg: float | None) -> bool:
        """Kare zamanı ve kalibre açılarla çağrılır; kural sağlanıyorsa True döner."""
        pitch_ok, self._pitch_basla = self._sure_doldu(
            t_s, self._pitch_basla, pitch_deg, self.ayar.pitch_esik_derece
        )
        roll_ok, self._roll_basla = self._sure_doldu(
            t_s,
            self._roll_basla,
            abs(roll_deg) if roll_deg is not None else None,
            self.ayar.roll_esik_derece,
        )
        return pitch_ok or roll_ok

    def _sure_doldu(
        self, t_s: float, basla: float | None, deger: float | None, esik: float
    ) -> tuple[bool, float | None]:
        if deger is None or deger < esik:
            return False, None
        if basla is None:
            basla = t_s
        return (t_s - basla) >= self.ayar.bas_sure_s, basla


def _winsound_bip(frekans_hz: int, sure_ms: int) -> bool:
    try:
        import winsound

        winsound.Beep(frekans_hz, sure_ms)
        return True
    except Exception:  # noqa: BLE001  Linux/CI veya sessiz ortamda çökmesin
        return False


class NabizSesi:
    """Tetiklendikten sonra `tutma_s` boyunca nabız gibi tekrarlayan bip."""

    def __init__(
        self,
        ayar: SesAyari,
        bip: Callable[[int, int], object] = _winsound_bip,
        saat: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ayar = ayar
        self._bip = bip
        self._saat = saat
        self._son_tetik: float | None = None
        self._dur = threading.Event()
        self._is_parcacigi: threading.Thread | None = None

    def aktif_mi(self) -> bool:
        son = self._son_tetik
        return son is not None and (self._saat() - son) < self.ayar.tutma_s

    def tetikle(self) -> None:
        """Sesi başlatır ya da süresini yeniler."""
        self._son_tetik = self._saat()
        if self._is_parcacigi is None and not self._dur.is_set():
            self._is_parcacigi = threading.Thread(target=self._dongu, daemon=True)
            self._is_parcacigi.start()

    def kapat(self) -> None:
        self._dur.set()
        if self._is_parcacigi is not None:
            self._is_parcacigi.join(timeout=1.0)

    def _dongu(self) -> None:
        while not self._dur.is_set():
            if self.aktif_mi():
                self._bip(BIP_FREKANS_HZ, self.ayar.vurus_ms)
                self._dur.wait(self.ayar.ara_ms / 1000)
            else:
                self._dur.wait(0.05)
