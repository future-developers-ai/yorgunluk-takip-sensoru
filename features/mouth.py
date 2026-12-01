"""Ağız ölçümü ve esneme sayacı (ClickUp G2).

MediaPipe'ın jawOpen skorundan ağız açıklığını alır, esnemeyi konuşmadan
kesintisiz açık kalma süresine göre ayırır ve son N dakikadaki esneme sayısını
tutar. Yüz bulunamadığında None döndürür.

Bu modül işaret veya yorgunluk kararı üretmez (G3 görevi ayrıdır).
"""

from collections import deque
from math import isfinite

from contracts import FaceObs, Features
from yorgunluk.config import AgizAyari, agiz_ayari_oku


class AgizOlcer:
    """Zaman sıralı jawOpen skorlarından esneme sayısını ve Features çıktısını üretir.

    Esneme tanımı: jawOpen > jaw_esik koşulu kesintisiz olarak en az
    min_sure_s saniye sürerse tek bir esneme olayı sayılır. Ağız kapalıya
    dönmeden aynı esneme birden fazla sayılmaz. Konuşmada ağız kısa aralıklarla
    açılıp kapandığı için min_sure_s aşılmaz ve esneme sayılmaz.
    """

    def __init__(self, ayar: AgizAyari | None = None) -> None:
        self.ayar = ayar if ayar is not None else agiz_ayari_oku()
        self._pencere_s = self.ayar.pencere_dk * 60.0
        self._son_t: float | None = None
        self._acik_baslangic: float | None = None
        self._bu_esneme_sayildi = False
        self._esnemeler: deque[float] = deque()

    @property
    def esneme_sayisi(self) -> int:
        """Son N dakikadaki esneme sayısı."""
        return len(self._esnemeler)

    def _pencereyi_temizle(self, t_s: float) -> None:
        while self._esnemeler and (t_s - self._esnemeler[0]) >= self._pencere_s - 1e-9:
            self._esnemeler.popleft()

    def guncelle(
        self,
        t_s: float,
        yuz_var: bool,
        jaw_open: float | None,
        parlaklik: float | None = None,
    ) -> Features | None:
        """Saniye cinsinden zaman, yüz varlığı ve 0–1 jawOpen skoru alır."""
        if not isfinite(t_s) or t_s < 0 or (self._son_t is not None and t_s <= self._son_t):
            raise ValueError("t_s sonlu, negatif olmayan ve kesin artan olmalı")
        self._son_t = t_s
        self._pencereyi_temizle(t_s)

        if not yuz_var or jaw_open is None or not isfinite(jaw_open) or not 0 <= jaw_open <= 1:
            self._acik_baslangic = None
            self._bu_esneme_sayildi = False
            return None

        if jaw_open > self.ayar.jaw_esik:
            if self._acik_baslangic is None:
                self._acik_baslangic = t_s
                self._bu_esneme_sayildi = False
            elif (
                not self._bu_esneme_sayildi
                and (t_s - self._acik_baslangic) >= self.ayar.min_sure_s
            ):
                self._esnemeler.append(t_s)
                self._bu_esneme_sayildi = True
        else:
            self._acik_baslangic = None
            self._bu_esneme_sayildi = False

        return Features(
            t_s=t_s,
            yuz_var=True,
            jaw_open=float(jaw_open),
            esneme_sayisi=len(self._esnemeler),
            parlaklik=parlaklik,
        )

    def obs_guncelle(self, obs: FaceObs) -> Features | None:
        """Casım'ın MediaPipe FaceObs çıktısını doğrudan kabul eder."""
        jaw = obs.jaw_open
        if jaw is None and obs.blendshapes is not None:
            jaw = obs.blendshapes.get("jawOpen")
        return self.guncelle(obs.t_s, obs.yuz_var, jaw, obs.parlaklik)
