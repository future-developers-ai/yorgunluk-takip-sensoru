"""Canlı sistem hız ölçümü (ClickUp G4).

Saniyedeki kare sayısını (FPS), kare başına işlem süresini (ms) ve ölçüm
yapılan bilgisayarın işlemci/bellek bilgisini raporlar.

Kullanım:
    python -m app.perf --source video.mp4 --kare-sayisi 300
    python -m app.perf --kare-sayisi 150
"""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import platform
import sys
import time

import numpy as np

from app.main import CanliSistem
from capture.source import KareKaynagi
from capture.tracker import YuzAnalizci

HEDEF_FPS = 15.0


@dataclass(frozen=True)
class HizSonucu:
    """Ölçüm sonucu ve donanım özeti."""

    kare_sayisi: int
    toplam_s: float
    fps: float
    ort_ms: float
    p50_ms: float
    p95_ms: float
    islemci: str
    cekirdek: int
    ram_gb: float | None
    hedef_gecti: bool


def _ram_gb() -> float | None:
    """Toplam sistem belleğini GB cinsinden döndürür (platform bağımsız)."""
    try:
        if os.name == "nt":
            import ctypes

            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            st = _MemStatus(dwLength=ctypes.sizeof(_MemStatus))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullTotalPhys / (1024**3), 1)
        elif hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            return round((pages * page_size) / (1024**3), 1)
    except Exception:  # noqa: BLE001
        return None
    return None


def hiz_olc(
    source: int | str | Path | None = None,
    kare_sayisi: int = 150,
    cozunurluk: tuple[int, int] = (640, 480),
) -> HizSonucu:
    """Gerçek video/webcam ya da sentetik karelerle uçtan uca hız ölçer."""
    sureler_ms: list[float] = []
    sistem = CanliSistem(kalibrasyon_s=0.0, ses_etkin=False)

    with YuzAnalizci() as analizci:
        if source is not None:
            t_bas = time.perf_counter()
            onceki_ms = -1
            with KareKaynagi(source, maks_kare=kare_sayisi) as kaynak:
                for kare in kaynak:
                    t0 = time.perf_counter()
                    ms = max(round(kare.t_s * 1000), onceki_ms + 1)
                    onceki_ms = ms
                    assert kare.goruntu is not None
                    obs = analizci.analiz_et(kare.goruntu, ms)
                    sistem.obs_isle(obs)
                    sureler_ms.append((time.perf_counter() - t0) * 1000.0)
            toplam_s = time.perf_counter() - t_bas
        else:
            w, h = cozunurluk
            sahte = np.full((h, w, 3), 120, dtype=np.uint8)
            t_bas = time.perf_counter()
            for i in range(kare_sayisi):
                t0 = time.perf_counter()
                obs = analizci.analiz_et(sahte, i * 33)
                sistem.obs_isle(obs)
                sureler_ms.append((time.perf_counter() - t0) * 1000.0)
            toplam_s = time.perf_counter() - t_bas

    n = len(sureler_ms)
    if n == 0 or toplam_s <= 0:
        raise RuntimeError("Ölçüm için işlenebilen kare bulunamadı")

    dizi = np.asarray(sureler_ms, dtype=float)
    fps = n / toplam_s
    return HizSonucu(
        kare_sayisi=n,
        toplam_s=toplam_s,
        fps=float(fps),
        ort_ms=float(np.mean(dizi)),
        p50_ms=float(np.median(dizi)),
        p95_ms=float(np.percentile(dizi, 95)),
        islemci=platform.processor() or platform.machine(),
        cekirdek=os.cpu_count() or 1,
        ram_gb=_ram_gb(),
        hedef_gecti=fps >= HEDEF_FPS,
    )


def tablo_yaz(sonuc: HizSonucu) -> str:
    """Ölçüm sonucunu Markdown tablosu olarak biçimlendirir."""
    ram = f"{sonuc.ram_gb} GB" if sonuc.ram_gb is not None else "Bilinmiyor"
    durum = "GEÇTİ" if sonuc.hedef_gecti else "KALDI"
    satirlar = [
        "| Ölçüt | Değer |",
        "|---|---|",
        f"| İşlenen kare | {sonuc.kare_sayisi} |",
        f"| Toplam süre | {sonuc.toplam_s:.2f} sn |",
        f"| Hız (FPS) | **{sonuc.fps:.1f} kare/sn** (hedef ≥ {HEDEF_FPS:.0f}) |",
        f"| Ortalama kare süresi | {sonuc.ort_ms:.1f} ms |",
        f"| Medyan / p95 kare süresi | {sonuc.p50_ms:.1f} ms / {sonuc.p95_ms:.1f} ms |",
        f"| İşlemci | {sonuc.islemci} ({sonuc.cekirdek} mantıksal çekirdek) |",
        f"| Bellek (RAM) | {ram} |",
        f"| Durum | {durum} |",
    ]
    return "\n".join(satirlar)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Canlı sistem hız ölçümü")
    parser.add_argument("--source", default=None, help="Webcam (0) veya video yolu; boşsa sentetik")
    parser.add_argument("--kare-sayisi", type=int, default=150)
    args = parser.parse_args(argv)
    sonuc = hiz_olc(source=args.source, kare_sayisi=args.kare_sayisi)
    print(tablo_yaz(sonuc))
    return 0 if sonuc.hedef_gecti else 1


if __name__ == "__main__":
    sys.exit(main())
