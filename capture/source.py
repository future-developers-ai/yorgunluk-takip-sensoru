"""Webcam veya video dosyasından gerçek zaman damgalı kare okuyucu (ClickUp G4).

Zaman bilgisi dosyanın bildirdiği sabit FPS'ten değil; canlı kamerada gerçek
monotonik saatten, video dosyasında ise karenin gerçek zaman damgasından
(`CAP_PROP_POS_MSEC`) alınır.
"""

from collections.abc import Iterator
from pathlib import Path
import time

import cv2

from contracts import Frame


def kaynak_coz(kaynak: int | str | Path) -> int | Path:
    """`--source` değerini kamera indeksi (int) veya dosya yoluna (Path) çevirir."""
    if isinstance(kaynak, int):
        return kaynak
    metin = str(kaynak).strip()
    if metin.isdigit():
        return int(metin)
    return Path(metin)


class KareKaynagi:
    """Webcam veya video dosyasından zaman sıralı `Frame` nesneleri üretir."""

    def __init__(
        self,
        kaynak: int | str | Path = 0,
        maks_kare: int | None = None,
    ) -> None:
        self.kaynak = kaynak_coz(kaynak)
        self.canli_mi = isinstance(self.kaynak, int)
        self.maks_kare = maks_kare
        self._cap: cv2.VideoCapture | None = None

    def ac(self) -> None:
        if self._cap is not None:
            return
        if not self.canli_mi and not Path(self.kaynak).exists():
            raise FileNotFoundError(f"Video dosyası bulunamadı: {self.kaynak}")
        hedef = self.kaynak if self.canli_mi else str(self.kaynak)
        cap = cv2.VideoCapture(hedef)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Görüntü kaynağı açılamadı: {self.kaynak}")
        if not self.canli_mi:
            cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        self._cap = cap

    def kapat(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def __enter__(self) -> "KareKaynagi":
        self.ac()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.kapat()

    def __iter__(self) -> Iterator[Frame]:
        self.ac()
        assert self._cap is not None
        baslangic = time.monotonic()
        onceki_t = -1.0
        sayac = 0
        while self.maks_kare is None or sayac < self.maks_kare:
            ok, kare = self._cap.read()
            if not ok or kare is None:
                break
            if self.canli_mi:
                t_s = time.monotonic() - baslangic
            else:
                pos_ms = self._cap.get(cv2.CAP_PROP_POS_MSEC)
                t_s = pos_ms / 1000.0 if pos_ms >= 0 else -1.0
                if t_s <= onceki_t:
                    fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
                    t_s = max(onceki_t + 1.0 / fps, 0.0)
            if t_s <= onceki_t:
                t_s = onceki_t + 1e-4
            onceki_t = t_s
            sayac += 1
            yield Frame(t_s=float(t_s), goruntu=kare)
