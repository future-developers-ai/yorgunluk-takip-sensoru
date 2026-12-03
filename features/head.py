"""Baş duruşu ölçümü ve baş açısı kalibrasyonu.

MediaPipe 4×4 dönüş matrisinin 3×3 rotasyon kısmından yaw, pitch ve roll
açılarını derece cinsinden hesaplar, kişinin normal duruşuna göre kalibre eder
ve baş düşmesi kuralı için pitch değişim hızını (derece/saniye) üretir.

İşaret kuralı (docs/sozlesme.md):
- yaw_deg   : sağa dönüş pozitif
- pitch_deg : öne eğilme pozitif
- roll_deg  : yana yatma
"""

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from contracts import FaceObs

CANLI_KALIBRASYON_S = 30.0
VERI_SETI_KALIBRASYON_S = 60.0


@dataclass(frozen=True)
class BasOlcumu:
    """Tek bir kare için kalibre edilmiş baş açıları ve pitch hızı."""

    t_s: float  # saniye
    yuz_var: bool
    yaw_deg: float | None = None  # kalibre nötr başa göre derece; sağa dönüş pozitif
    pitch_deg: float | None = None  # kalibre nötr başa göre derece; öne eğilme pozitif
    roll_deg: float | None = None  # kalibre nötr başa göre derece; yana yatma
    pitch_hizi_deg_s: float | None = None  # pitch değişim hızı, derece/saniye
    kalibre_mi: bool = False  # baş açısı kalibrasyonu tamamlandı mı?


def _rotasyon_matrisi(matris: np.ndarray) -> np.ndarray:
    """4×4, 3×3 veya 16 elemanlı düz diziden sonlu 3×3 rotasyon matrisini çıkarır."""
    dizi = np.asarray(matris, dtype=float)
    if dizi.shape == (16,):
        dizi = dizi.reshape(4, 4)
    if dizi.shape == (4, 4):
        rot = dizi[:3, :3]
    elif dizi.shape == (3, 3):
        rot = dizi
    else:
        raise ValueError(f"Beklenmeyen matris boyutu: {dizi.shape}; (4, 4), (3, 3) veya (16,) olmalı")
    if not np.all(np.isfinite(rot)):
        raise ValueError("Dönüş matrisinde NaN veya sonsuz değer var")
    return rot


def _matris_gecerli_mi(matris: np.ndarray | None) -> bool:
    if matris is None:
        return False
    dizi = np.asarray(matris, dtype=float)
    return dizi.size in (9, 16) and bool(np.all(np.isfinite(dizi)))


def matristen_acilar(matris: np.ndarray) -> tuple[float, float, float]:
    """Dönüş matrisinin 3×3 kısmından (yaw, pitch, roll) açılarını derece olarak döndürür.

    `scipy.spatial.transform.Rotation` üzerinde içsel YXZ sırası kullanılır:
    - yaw   (Y ekseni): sağa dönüş pozitif
    - pitch (X ekseni): öne eğilme pozitif
    - roll  (Z ekseni): yana yatma
    """
    rot = _rotasyon_matrisi(matris)
    yaw, pitch, roll = Rotation.from_matrix(rot).as_euler("YXZ", degrees=True)
    return float(yaw), float(pitch), float(roll)


class BasOlcer:
    """Kareleri zaman sırasıyla alıp kalibre baş açıları ve pitch hızı üretir.

    Her video ya da canlı oturum için yeni nesne kurulur. Veri setinde uyanık
    (sınıf 0) videonun ilk 60 saniyesinde bulunan `notr_acilar`, aynı kişinin
    diğer videolarına `BasOlcer(notr_acilar=...)` ile doğrudan aktarılabilir.
    """

    def __init__(
        self,
        kalibrasyon_s: float = CANLI_KALIBRASYON_S,
        notr_acilar: tuple[float, float, float] | None = None,
        yumusatma_alfa: float = 1.0,
    ) -> None:
        if kalibrasyon_s < 0:
            raise ValueError(f"kalibrasyon_s negatif olamaz: {kalibrasyon_s}")
        if not 0.0 < yumusatma_alfa <= 1.0:
            raise ValueError(f"yumusatma_alfa (0, 1] aralığında olmalı: {yumusatma_alfa}")
        self._kalibrasyon_s = float(kalibrasyon_s)
        self._alfa = float(yumusatma_alfa)
        self._son_t: float | None = None
        self._kalibrasyon_baslangic: float | None = None
        self._ornekler: list[tuple[float, float, float]] = []
        self._onceki_acilar: tuple[float, float, float] | None = None
        self._onceki_pitch: float | None = None
        self._onceki_pitch_t: float | None = None

        if notr_acilar is not None:
            self._notr_acilar = tuple(float(a) for a in notr_acilar)
            self._notr_rot = Rotation.from_euler("YXZ", self._notr_acilar, degrees=True)
            self._kalibre_mi = True
        elif self._kalibrasyon_s == 0.0:
            self._notr_acilar = (0.0, 0.0, 0.0)
            self._notr_rot = Rotation.identity()
            self._kalibre_mi = True
        else:
            self._notr_acilar = (0.0, 0.0, 0.0)
            self._notr_rot = Rotation.identity()
            self._kalibre_mi = False

    @property
    def kalibre_mi(self) -> bool:
        return self._kalibre_mi

    @property
    def notr_acilar(self) -> tuple[float, float, float]:
        """Kalibrasyonda kaydedilen (yaw, pitch, roll) nötr duruş açıları (derece)."""
        return self._notr_acilar

    def kalibre_et(self, matrisler: Iterable[np.ndarray | None]) -> tuple[float, float, float]:
        """Verilen dönüş matrislerinden ortanca nötr baş duruşunu hesaplar ve kilitler."""
        ornekler = [matristen_acilar(m) for m in matrisler if _matris_gecerli_mi(m)]
        if not ornekler:
            raise ValueError("Kalibrasyon için geçerli dönüş matrisi bulunamadı")
        medyan = np.median(np.asarray(ornekler, dtype=float), axis=0)
        self._notr_acilar = (float(medyan[0]), float(medyan[1]), float(medyan[2]))
        self._notr_rot = Rotation.from_euler("YXZ", self._notr_acilar, degrees=True)
        self._kalibre_mi = True
        return self._notr_acilar

    def _kalibrasyon_guncelle(self, t_s: float, ham_acilar: tuple[float, float, float]) -> None:
        if self._kalibrasyon_baslangic is None:
            self._kalibrasyon_baslangic = t_s
        self._ornekler.append(ham_acilar)
        medyan = np.median(np.asarray(self._ornekler, dtype=float), axis=0)
        self._notr_acilar = (float(medyan[0]), float(medyan[1]), float(medyan[2]))
        self._notr_rot = Rotation.from_euler("YXZ", self._notr_acilar, degrees=True)
        if t_s - self._kalibrasyon_baslangic >= self._kalibrasyon_s:
            self._kalibre_mi = True

    def guncelle(
        self,
        t_s: float,
        yuz_var: bool,
        matris: np.ndarray | None,
    ) -> BasOlcumu:
        """Tek karenin zamanı, yüz varlığı ve dönüş matrisiyle baş ölçümü üretir."""
        if self._son_t is not None and t_s < self._son_t:
            raise ValueError(f"Zaman geri gitti: {self._son_t} -> {t_s}")
        self._son_t = float(t_s)

        if not yuz_var or not _matris_gecerli_mi(matris):
            self._onceki_acilar = None
            self._onceki_pitch = None
            self._onceki_pitch_t = None
            return BasOlcumu(t_s=float(t_s), yuz_var=False, kalibre_mi=self._kalibre_mi)

        rot = Rotation.from_matrix(_rotasyon_matrisi(matris))
        ham_yaw, ham_pitch, ham_roll = rot.as_euler("YXZ", degrees=True)
        if not self._kalibre_mi:
            self._kalibrasyon_guncelle(float(t_s), (float(ham_yaw), float(ham_pitch), float(ham_roll)))

        goreli = self._notr_rot.inv() * rot
        yaw, pitch, roll = goreli.as_euler("YXZ", degrees=True)
        yaw_f, pitch_f, roll_f = float(yaw), float(pitch), float(roll)

        if self._onceki_acilar is not None and self._alfa < 1.0:
            oy, op, oroll = self._onceki_acilar
            a = self._alfa
            yaw_f = a * yaw_f + (1.0 - a) * oy
            pitch_f = a * pitch_f + (1.0 - a) * op
            roll_f = a * roll_f + (1.0 - a) * oroll
        self._onceki_acilar = (yaw_f, pitch_f, roll_f)

        pitch_hizi: float | None = None
        if self._onceki_pitch is not None and self._onceki_pitch_t is not None:
            dt = float(t_s) - self._onceki_pitch_t
            if dt > 0:
                pitch_hizi = (pitch_f - self._onceki_pitch) / dt

        self._onceki_pitch = pitch_f
        self._onceki_pitch_t = float(t_s)

        return BasOlcumu(
            t_s=float(t_s),
            yuz_var=True,
            yaw_deg=yaw_f,
            pitch_deg=pitch_f,
            roll_deg=roll_f,
            pitch_hizi_deg_s=pitch_hizi,
            kalibre_mi=self._kalibre_mi,
        )

    def obs_guncelle(self, obs: FaceObs) -> BasOlcumu:
        """Doğrudan FaceObs nesnesinden baş ölçümü üretir."""
        return self.guncelle(obs.t_s, obs.yuz_var, obs.transformation_matrix)


def _webcam_kontrol(kalibrasyon_s: float = 3.0) -> None:
    """Webcam üzerinde işaret yönlerini hızlıca kontrol etmek için yardımcı.

    Tuşlar:
        c : Kameraya düz bakarken kalibrasyonu sıfırdan başlat
        q : Çıkış
    """
    import time

    import cv2

    from capture.tracker import YuzAnalizci

    olcer = BasOlcer(kalibrasyon_s=kalibrasyon_s, yumusatma_alfa=0.35)
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Webcam açılamadı")
    baslangic = time.monotonic()
    kalibre_bas = baslangic
    try:
        with YuzAnalizci() as analizci:
            while True:
                ok, kare = cap.read()
                if not ok:
                    break
                simdi = time.monotonic()
                t_s = simdi - baslangic
                obs = analizci.analiz_et(kare, int(t_s * 1000))
                olcum = olcer.obs_guncelle(obs)

                cv2.rectangle(kare, (0, 0), (kare.shape[1], 68), (0, 0, 0), -1)
                if olcum.yuz_var and olcum.yaw_deg is not None and olcum.pitch_deg is not None:
                    h_yaw, h_pitch, h_roll = matristen_acilar(obs.transformation_matrix)
                    if olcum.kalibre_mi:
                        durum = "KALIBRE"
                    else:
                        kalan = max(0.0, kalibrasyon_s - (simdi - kalibre_bas))
                        durum = f"DUZ BAK ({kalan:.1f}s)"
                    ust = (
                        f"[{durum}] yaw:{olcum.yaw_deg:+.1f} "
                        f"pitch:{olcum.pitch_deg:+.1f} roll:{olcum.roll_deg:+.1f}"
                    )
                    alt = (
                        f"HAM yaw:{h_yaw:+.1f} pitch:{h_pitch:+.1f} roll:{h_roll:+.1f} "
                        f"| c: kalibre  q: cikis"
                    )
                else:
                    ust = "Yuz algilanmadi"
                    alt = "c: kalibre  q: cikis"

                cv2.putText(kare, ust, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.68, (0, 255, 0), 2)
                cv2.putText(kare, alt, (10, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
                cv2.imshow("Bas Olcum Kontrol (c: kalibre, q: cikis)", kare)
                tus = cv2.waitKey(1) & 0xFF
                if tus == ord("q"):
                    break
                if tus == ord("c"):
                    olcer = BasOlcer(kalibrasyon_s=kalibrasyon_s, yumusatma_alfa=0.35)
                    kalibre_bas = simdi
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    _webcam_kontrol()
