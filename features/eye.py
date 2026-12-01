"""Göz ölçümü (ClickUp G2): skor, kişisel kalibrasyon, PERCLOS ve kapanma süresi.

Her video/oturum için yeni GozOlcer oluşturulur. Veri setinde kişinin sınıf 0
videosunun ilk 60 saniyesindeki acik_goz_skor değeri, aynı kişinin 5 ve 10
videolarındaki yeni ölçerlere aktarılır. Kalibrasyon kareleri ölçüme katılmaz.
Bu modül işaret veya yorgunluk kararı üretmez.
"""

from collections import deque
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from statistics import median
from typing import Literal

import tomllib

from contracts import FaceObs, Features

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class GozAyari:
    kalibrasyon_canli_s: float  # saniye
    kalibrasyon_veri_s: float  # saniye; yalnızca kişinin sınıf 0 videosunda
    perclos_pencere_s: float  # saniye
    kapali_esik_orani: float  # açık göz skoru ile 1 arasındaki mesafenin oranı

    def __post_init__(self) -> None:
        for ad in ("kalibrasyon_canli_s", "kalibrasyon_veri_s", "perclos_pencere_s"):
            deger = getattr(self, ad)
            if not isfinite(deger) or deger <= 0:
                raise ValueError(f"[eye].{ad} sonlu ve pozitif olmalı")
        if not isfinite(self.kapali_esik_orani) or not 0 < self.kapali_esik_orani < 1:
            raise ValueError("[eye].kapali_esik_orani 0 ile 1 arasında olmalı")


def ayar_oku(yol: Path = CONFIG) -> GozAyari:
    """Ortak okuyucu hazır olana kadar yalnızca [eye] ölçüm alanlarını okur."""
    alanlar = GozAyari.__dataclass_fields__
    with open(yol, "rb") as dosya:
        bolum = tomllib.load(dosya).get("eye", {})
    eksik = alanlar.keys() - bolum.keys()
    if eksik:
        raise ValueError(f"[eye] eksik ayarlar: {', '.join(sorted(eksik))}")
    # G3'te eklenecek işaret eşikleri aynı bölümde bulunabilir.
    return GozAyari(**{ad: bolum[ad] for ad in alanlar})


class GozOlcer:
    """Zaman sıralı göz skorlarını sözleşmeye uygun Features çıktısına çevirir.

    Kalibrasyonda yalnızca skor doludur; perclos ve kapali_sure_s None kalır.
    Yüz/skor eksikse None döner, o kare PERCLOS paydasına girmez ve kesintisiz
    kapanma sıfırlanır. PERCLOS (t-pencere, t] içindeki geçerli ölçüm karelerinin
    kapalı oranıdır; 60 saniye dolmadan mevcut geçerli karelerle hesaplanır.
    """

    def __init__(
        self,
        ayar: GozAyari | None = None,
        *,
        mod: Literal["canli", "veri_seti"] = "canli",
        acik_goz_skor: float | None = None,
    ) -> None:
        if mod not in ("canli", "veri_seti"):
            raise ValueError("mod canli veya veri_seti olmalı")
        self.ayar = ayar if ayar is not None else ayar_oku()
        self._kalibrasyon_s = (
            self.ayar.kalibrasyon_canli_s if mod == "canli" else self.ayar.kalibrasyon_veri_s
        )
        if acik_goz_skor is not None and (
            not isfinite(acik_goz_skor) or not 0 <= acik_goz_skor < 1
        ):
            raise ValueError("acik_goz_skor sonlu ve [0, 1) aralığında olmalı")
        self._acik_goz_skor = acik_goz_skor
        self._baslangic: float | None = None
        self._son_t: float | None = None
        self._kalibrasyon_skorlari: list[float] = []
        self._kareler: deque[tuple[float, bool]] = deque()
        self._kapali_kare_sayisi = 0
        self._kapali_baslangic: float | None = None

    @property
    def kalibre_mi(self) -> bool:
        return self._acik_goz_skor is not None

    @property
    def acik_goz_skor(self) -> float | None:
        """Sınıf 0 videosundan aynı kişinin diğer videolarına taşınan medyan."""
        return self._acik_goz_skor

    @property
    def kapali_esik(self) -> float | None:
        if self._acik_goz_skor is None:
            return None
        return self._acik_goz_skor + self.ayar.kapali_esik_orani * (1 - self._acik_goz_skor)

    def guncelle(
        self,
        t_s: float,
        yuz_var: bool,
        eye_blink_left: float | None,
        eye_blink_right: float | None,
        parlaklik: float | None = None,
    ) -> Features | None:
        """Saniye ve iki 0–1 skor alır; aynı arayüz parquet satırlarında kullanılır."""
        if not isfinite(t_s) or t_s < 0 or (self._son_t is not None and t_s <= self._son_t):
            raise ValueError("t_s sonlu, negatif olmayan ve kesin artan olmalı")
        self._son_t = t_s
        if self._baslangic is None:
            self._baslangic = t_s
        sinir = t_s - self.ayar.perclos_pencere_s
        while self._kareler and self._kareler[0][0] <= sinir:
            _, kapali = self._kareler.popleft()
            self._kapali_kare_sayisi -= int(kapali)

        skorlar = (eye_blink_left, eye_blink_right)
        if not yuz_var or any(s is None or not isfinite(s) or not 0 <= s <= 1 for s in skorlar):
            self._kapali_baslangic = None
            return None
        skor = (eye_blink_left + eye_blink_right) / 2

        if not self.kalibre_mi:
            if t_s - self._baslangic < self._kalibrasyon_s:
                self._kalibrasyon_skorlari.append(skor)
                return Features(t_s=t_s, yuz_var=True, goz_kapali_skor=skor, parlaklik=parlaklik)
            if not self._kalibrasyon_skorlari:
                raise ValueError(
                    "Kalibrasyon aralığında geçerli göz skoru yok; oturumu yeniden başlatın"
                )
            acik_skor = float(median(self._kalibrasyon_skorlari))
            if acik_skor >= 1:
                raise ValueError("Kalibrasyonda gözler kapalı; açık gözle yeniden başlatın")
            self._acik_goz_skor = acik_skor
            self._kalibrasyon_skorlari.clear()

        kapali = skor > self.kapali_esik
        if kapali:
            if self._kapali_baslangic is None:
                self._kapali_baslangic = t_s
            sure = t_s - self._kapali_baslangic
        else:
            self._kapali_baslangic = None
            sure = 0.0
        self._kareler.append((t_s, kapali))
        self._kapali_kare_sayisi += int(kapali)
        return Features(
            t_s=t_s,
            yuz_var=True,
            goz_kapali_skor=skor,
            perclos=self._kapali_kare_sayisi / len(self._kareler),
            kapali_sure_s=sure,
            parlaklik=parlaklik,
        )

    def obs_guncelle(self, obs: FaceObs) -> Features | None:
        """Casım'ın MediaPipe çıktısını doğrudan kabul eder."""
        sol, sag = obs.eye_blink_left, obs.eye_blink_right
        if obs.blendshapes is not None:
            if sol is None:
                sol = obs.blendshapes.get("eyeBlinkLeft")
            if sag is None:
                sag = obs.blendshapes.get("eyeBlinkRight")
        return self.guncelle(obs.t_s, obs.yuz_var, sol, sag, obs.parlaklik)
