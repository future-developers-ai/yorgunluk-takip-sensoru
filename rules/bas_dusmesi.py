"""Baş düşmesi işareti kuralı (ClickUp G3).

Uyuklayan kişinin başının hızla öne düşmesini ve aynı anda gözlerin kapalı
olmasını `bas_dusmesi` (güçlü) işareti olarak üretir. Kitap okuma veya telefona
bakma (baş eğik, göz açık) durumlarında işaret üretmez.

Tüm eşikler `config.toml` içindeki `[head]` ve `[visibility]` bölümlerinden
okunur; kodda sabit eşik sayısı yoktur.
"""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from contracts import Features, Isaret
from yorgunluk.config import CONFIG, VisibilityAyari, bolum_oku


@dataclass(frozen=True)
class BasAyari:
    """config.toml içindeki [head] bölümü."""

    pitch_esik_derece: float  # nötr başa göre öne eğilme eşiği (derece)
    pitch_hiz_esik: float  # hızlı baş düşmesi eşiği (derece/saniye)
    goz_kapali_esik: float  # 0–1 arası göz kapalı skoru eşiği

    def __post_init__(self) -> None:
        if not isfinite(self.pitch_esik_derece) or self.pitch_esik_derece <= 0:
            raise ValueError("[head].pitch_esik_derece sonlu ve pozitif olmalı")
        if not isfinite(self.pitch_hiz_esik) or self.pitch_hiz_esik <= 0:
            raise ValueError("[head].pitch_hiz_esik sonlu ve pozitif olmalı")
        if not isfinite(self.goz_kapali_esik) or not 0 < self.goz_kapali_esik < 1:
            raise ValueError("[head].goz_kapali_esik sonlu ve (0, 1) aralığında olmalı")


def bas_ayari_oku(yol: Path = CONFIG) -> BasAyari:
    """config.toml dosyasındaki [head] bölümünü okur ve doğrular."""
    return bolum_oku("head", BasAyari, yol)


def bas_dusmesi_isareti(
    t_s: float,
    yuz_var: bool,
    pitch_deg: float | None,
    pitch_hizi_deg_s: float | None,
    goz_kapali_skor: float | None,
    parlaklik: float | None = None,
    bas_ayari: BasAyari | None = None,
    gorunurluk_ayari: VisibilityAyari | None = None,
) -> Isaret | None:
    """Üç koşul birlikte sağlanırsa `bas_dusmesi` güçlü işaretini döndürür.

    Koşullar:
    1. `pitch_deg >= bas_ayari.pitch_esik_derece` (öne eğilme)
    2. `pitch_hizi_deg_s >= bas_ayari.pitch_hiz_esik` (hızlı iniş)
    3. `goz_kapali_skor >= bas_ayari.goz_kapali_esik` (gözler kapalı)

    Yüz görünmüyorsa, görüntü karanlıksa veya herhangi bir ölçüm eksikse None döner.
    """
    if not yuz_var:
        return None

    ayar = bas_ayari if bas_ayari is not None else bas_ayari_oku()
    vis = (
        gorunurluk_ayari
        if gorunurluk_ayari is not None
        else bolum_oku("visibility", VisibilityAyari)
    )

    if parlaklik is not None and parlaklik < vis.parlaklik_esik:
        return None

    if pitch_deg is None or pitch_hizi_deg_s is None or goz_kapali_skor is None:
        return None

    if (
        pitch_deg >= ayar.pitch_esik_derece
        and pitch_hizi_deg_s >= ayar.pitch_hiz_esik
        and goz_kapali_skor >= ayar.goz_kapali_esik
    ):
        neden = f"bas_dusmesi_{int(round(pitch_deg))}derece"
        return Isaret(
            ad="bas_dusmesi",
            guc="guclu",
            t_s=float(t_s),
            neden=neden,
        )

    return None


class BasDusmesiKurali:
    """Zaman sıralı `Features` akışından `bas_dusmesi` işareti üretir.

    Dışarıdan `pitch_hizi_deg_s` verilmezse ardışık geçerli karelerden
    pitch değişim hızını otomatik hesaplar.
    """

    def __init__(
        self,
        bas_ayari: BasAyari | None = None,
        gorunurluk_ayari: VisibilityAyari | None = None,
    ) -> None:
        self.bas_ayari = bas_ayari if bas_ayari is not None else bas_ayari_oku()
        self.gorunurluk_ayari = (
            gorunurluk_ayari
            if gorunurluk_ayari is not None
            else bolum_oku("visibility", VisibilityAyari)
        )
        self._son_t: float | None = None
        self._onceki_pitch: float | None = None
        self._onceki_pitch_t: float | None = None

    def degerlendir(
        self,
        ozellikler: Features | None,
        pitch_hizi_deg_s: float | None = None,
    ) -> Isaret | None:
        """Tek bir `Features` kaydını değerlendirir."""
        if ozellikler is None:
            return None
        if self._son_t is not None and ozellikler.t_s < self._son_t:
            raise ValueError(f"Zaman geri gitti: {self._son_t} -> {ozellikler.t_s}")
        self._son_t = float(ozellikler.t_s)

        if not ozellikler.yuz_var or ozellikler.pitch_deg is None:
            self._onceki_pitch = None
            self._onceki_pitch_t = None
            return None

        hiz = pitch_hizi_deg_s
        if hiz is None and self._onceki_pitch is not None and self._onceki_pitch_t is not None:
            dt = float(ozellikler.t_s) - self._onceki_pitch_t
            if dt > 0:
                hiz = (ozellikler.pitch_deg - self._onceki_pitch) / dt

        self._onceki_pitch = ozellikler.pitch_deg
        self._onceki_pitch_t = float(ozellikler.t_s)

        return bas_dusmesi_isareti(
            t_s=ozellikler.t_s,
            yuz_var=ozellikler.yuz_var,
            pitch_deg=ozellikler.pitch_deg,
            pitch_hizi_deg_s=hiz,
            goz_kapali_skor=ozellikler.goz_kapali_skor,
            parlaklik=ozellikler.parlaklik,
            bas_ayari=self.bas_ayari,
            gorunurluk_ayari=self.gorunurluk_ayari,
        )
