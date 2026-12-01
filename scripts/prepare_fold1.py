"""Fold1 etiketlerini üretir, mevcut çıkarımı çalıştırır ve satır sayısını denetler.

Ham görüntüler ve raporlar data/ altında kalır. Çıkarım scripts.extract.isle ile
yapılır; hiçbir kare atlanmaz veya yeniden boyutlandırılmaz.
"""

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import cv2
import mediapipe  # noqa: F401  Windows: pandas/pyarrow'dan önce yüklenir
import pandas as pd
import pyarrow.parquet as pq

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from scripts.extract import cikti_adi, isle, videolar  # noqa: E402
from src.sozlesme import dogrula  # noqa: E402


def metadata(video: Path, kaynak: Path) -> dict:
    cap = cv2.VideoCapture(str(video))
    try:
        if not cap.isOpened():
            raise ValueError(f"Video açılamadı: {video}")
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        kare = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0 or kare <= 0:
            raise ValueError(f"Geçersiz FPS/kare sayısı: {video}")
        return {
            "katilimci": int(video.parent.name),
            "video": video.relative_to(kaynak).as_posix(),
            "sinif": int(video.stem),
            "sure_sn": kare / fps,
            "fps": fps,
            "kaynak_kare_sayisi": kare,
            "donus_derece": int(cap.get(cv2.CAP_PROP_ORIENTATION_META)),
            "parquet": cikti_adi(video),
        }
    finally:
        cap.release()


def json_yaz(yol: Path, veri: dict | list) -> None:
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    gecici.replace(yol)


def isci(video: str, hedef: str, beklenen: int, durum: str) -> dict:
    cv2.setNumThreads(1)
    baslangic = time.monotonic()
    hedef = Path(hedef)
    durum = Path(durum)
    json_yaz(durum, {"video": video, "durum": "isleniyor", "pid": os.getpid()})
    try:
        if hedef.exists():
            df = pd.read_parquet(hedef)
            dogrula(df)
            atlandi = True
        else:
            df = isle(Path(video))
            dogrula(df)
            atlandi = False
        if len(df) != beklenen:
            raise ValueError(f"Kaynak kare {beklenen}, parquet satır {len(df)}; eşit değil")
        if not atlandi:
            yarim = hedef.with_suffix(".yarim")
            df.to_parquet(yarim, index=False)
            yarim.replace(hedef)
        # Yazılmış dosyanın fiziksel satır sayısı da doğrulanır.
        if pq.ParquetFile(hedef).metadata.num_rows != beklenen:
            raise ValueError("Yazılan parquet satır sayısı eşleşmiyor")
        sonuc = {
            "video": video,
            "parquet": str(hedef),
            "durum": "dogrulandi",
            "kaynak_kare_sayisi": beklenen,
            "parquet_satir_sayisi": len(df),
            "yuz_bulunan_kare": int(df.yuz_var.sum()),
            "zaten_vardi": atlandi,
            "islem_suresi_sn": round(time.monotonic() - baslangic, 2),
        }
    except Exception as hata:  # noqa: BLE001  Bir video hatasi digerlerini durdurmasin
        sonuc = {"video": video, "durum": "hata", "hata": str(hata)}
    json_yaz(durum, sonuc)
    return sonuc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--metadata-only", action="store_true")
    args = parser.parse_args()
    kaynak = KOK / "data/uta/Fold1"
    cikti = KOK / "data/parquet/Fold1"
    rapor = KOK / "data/reports/Fold1"
    cikti.mkdir(parents=True, exist_ok=True)
    rapor.mkdir(parents=True, exist_ok=True)
    liste = videolar(kaynak)
    satirlar = [metadata(v, kaynak) for v in liste]
    kisiler = {s["katilimci"] for s in satirlar}
    if len(liste) != 36 or len(kisiler) != 12:
        raise ValueError("Fold1 için 12 kişi ve 36 video bekleniyor")
    for kisi in kisiler:
        etiketler = [s["sinif"] for s in satirlar if s["katilimci"] == kisi]
        if sorted(etiketler) != [0, 5, 10]:
            raise ValueError(f"Katılımcı {kisi}: sınıflar hatalı")
    alanlar = ["katilimci", "video", "sinif", "sure_sn", "fps"]
    etiket = KOK / "labels/Fold1.csv"
    gecici = etiket.with_suffix(".tmp")
    with gecici.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=alanlar, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(satirlar)
    gecici.replace(etiket)
    json_yaz(rapor / "metadata.json", satirlar)
    print(
        f"Etiketler hazır: {len(kisiler)} kişi, {len(liste)} video, "
        f"{sum(s['kaynak_kare_sayisi'] for s in satirlar)} kaynak kare",
        flush=True,
    )
    if args.metadata_only:
        return 0
    sonuclar = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        isler = [
            pool.submit(
                isci,
                str(v),
                str(cikti / s["parquet"]),
                s["kaynak_kare_sayisi"],
                str(rapor / (s["parquet"] + ".json")),
            )
            for v, s in zip(liste, satirlar)
        ]
        for islem in as_completed(isler):
            sonuc = islem.result()
            sonuclar.append(sonuc)
            json_yaz(rapor / "sonuclar.json", sonuclar)
            print(
                json.dumps({"tamamlanan": len(sonuclar), **sonuc}, ensure_ascii=False), flush=True
            )
    dogru = [s for s in sonuclar if s["durum"] == "dogrulandi"]
    ozet = {
        "video_sayisi": len(liste),
        "dogrulanan": len(dogru),
        "hatali": len(sonuclar) - len(dogru),
        "toplam_satir": sum(s["parquet_satir_sayisi"] for s in dogru),
        "sayim_yontemi": "OpenCV kaynak kare metadatası ile parquet fiziksel satır sayısı",
        "kare_atlandi": False,
        "goruntu_yeniden_boyutlandirildi": False,
        "ortak_klasore_yuklendi": False,
    }
    json_yaz(rapor / "ozet.json", ozet)
    print(json.dumps(ozet, ensure_ascii=False), flush=True)
    return 0 if len(dogru) == len(liste) else 1


if __name__ == "__main__":
    raise SystemExit(main())
