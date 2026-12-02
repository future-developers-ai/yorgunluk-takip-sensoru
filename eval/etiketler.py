"""Etiket CSV'leri ile parquet dosyalarini capraz kontrol eder."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

GEREKLI_SUTUNLAR = {"katilimci", "video", "sinif", "sure_sn", "fps"}
PARQUET_DESENI = re.compile(r"^F(\d+)_kisi(\d+)_(\d+)$")
MUTLAK_TOLERANS_SN = 2.0
GORECE_TOLERANS = 0.02


def _sinif_from_stem(stem: str) -> int | None:
    """'10', '10_1' gibi govde adindan ilk parcanin sinifini verir."""
    ilk = stem.split("_")[0]
    return int(ilk) if ilk.isdigit() else None


def etiketleri_oku(klasor: Path) -> dict[tuple[int, int], dict]:
    """Klasordeki etiket CSV'lerini (katilimci, sinif) -> bilgi sozlugune cevirir."""
    sonuc: dict[tuple[int, int], dict] = {}
    for yol in sorted(Path(klasor).glob("*.csv")):
        df = pd.read_csv(yol)
        if not GEREKLI_SUTUNLAR.issubset(df.columns):
            continue  # ornegin donus.csv
        for satir in df.itertuples(index=False):
            video = str(satir.video)
            sinif = _sinif_from_stem(Path(video).stem)
            if sinif is None:
                continue
            anahtar = (int(satir.katilimci), sinif)
            if anahtar in sonuc:
                continue  # 10_1 / 10_2: ilk parca korunur
            sonuc[anahtar] = {
                "sure_sn": float(satir.sure_sn),
                "fps": float(satir.fps),
                "video": video,
            }
    return sonuc


def _parquet_anahtari(yol: Path) -> tuple[int, int] | None:
    m = PARQUET_DESENI.match(yol.stem)
    return (int(m.group(2)), int(m.group(3))) if m else None


def capraz_kontrol(parquet_klasoru: Path, etiket_klasoru: Path) -> list[str]:
    """Parquet ve etiketler arasindaki tutarsizliklari okunur metin olarak dondurur."""
    etiketler = etiketleri_oku(etiket_klasoru)
    parquetler: dict[tuple[int, int], Path] = {}
    for yol in sorted(Path(parquet_klasoru).glob("*.parquet")):
        anahtar = _parquet_anahtari(yol)
        if anahtar is not None:
            parquetler[anahtar] = yol

    sorunlar: list[str] = []
    for anahtar, yol in parquetler.items():
        if anahtar not in etiketler:
            sorunlar.append(f"{yol.name}: etiket satiri yok (katilimci {anahtar[0]}, sinif {anahtar[1]})")
            continue
        t = pd.read_parquet(yol, columns=["t_s"])["t_s"]
        if t.empty:
            sorunlar.append(f"{yol.name}: parquet bos")
            continue
        sure = float(t.iloc[-1] - t.iloc[0])
        beklenen = etiketler[anahtar]["sure_sn"]
        fark = abs(sure - beklenen)
        if fark > MUTLAK_TOLERANS_SN and fark > GORECE_TOLERANS * beklenen:
            sorunlar.append(
                f"{yol.name}: sure uyusmuyor, parquet {sure:.1f} sn, etiket {beklenen:.1f} sn (fark {fark:.1f} sn)"
            )
    for anahtar, bilgi in etiketler.items():
        if anahtar not in parquetler:
            sorunlar.append(
                f"etiket {bilgi['video']} (katilimci {anahtar[0]}, sinif {anahtar[1]}): parquet yok"
            )
    return sorunlar
