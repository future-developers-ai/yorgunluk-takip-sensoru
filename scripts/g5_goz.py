"""G5 göz eşiği denemeleri: Fold1–2'de seçim, seçilmiş eşikle Fold3 kontrolü."""

import argparse
import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

# Her süreç bir CPU kullanır; BLAS'ın süreç başına tekrar iş parçacığı açmasını önle.
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval import toplu  # noqa: E402
from eval.olcutler import olcutler  # noqa: E402
from scripts.check_splits import oku as splits_oku  # noqa: E402

KOK = Path(__file__).resolve().parent.parent


def manifest(klasor: Path, fold: int, kisiler: set[int], etiket: Path) -> list[dict]:
    """Yalnızca beklenen fold/kişi/sınıfları kabul et; eksik veride dur."""
    import pandas as pd

    beklenen = {f"F{fold}_kisi{k:02d}_{s}.parquet" for k in kisiler for s in (0, 5, 10)}
    bulunan = {p.name: p for p in klasor.glob("*.parquet")}
    if set(bulunan) != beklenen:
        raise ValueError(
            f"Fold{fold}: eksik={sorted(beklenen - bulunan.keys())}, "
            f"fazla={sorted(bulunan.keys() - beklenen)}"
        )
    df = pd.read_csv(etiket)
    hedef = {(k, s) for k in kisiler for s in (0, 5, 10)}
    sureler = {}
    parcalar = {}
    for (kisi, sinif), grup in df.groupby(["katilimci", "sinif"]):
        key = (int(kisi), int(sinif))
        if len(grup) > 1:
            adlar = {Path(str(v)).stem for v in grup.video}
            beklenen_parcalar = {f"{int(sinif)}_{i}" for i in range(1, len(grup) + 1)}
            if adlar != beklenen_parcalar:
                raise ValueError(f"Fold{fold}: beklenmeyen tekrar etiket: {key}")
        sureler[key] = float(grup.sure_sn.sum())
        parcalar[key] = len(grup)
    if set(sureler) != hedef:
        raise ValueError(f"Fold{fold}: etiketlerde eksik/farklı kişi-sınıf var")
    sonuc = []
    for name, p in sorted(bulunan.items()):
        t = pd.read_parquet(p, columns=["t_s"])["t_s"]
        esle = toplu.AD_DESENI.fullmatch(name)
        key = (int(esle["kisi"]), int(esle["sinif"]))
        beklenen_sure = sureler[key]
        if t.empty or abs(float(t.iloc[-1] - t.iloc[0]) - beklenen_sure) > max(
            2, 0.02 * beklenen_sure
        ):
            raise ValueError(f"Süre/etiket uyuşmazlığı: {name}")
        sonuc.append(
            {
                "name": name,
                "bytes": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "kaynak_parcalari": parcalar[key],
            }
        )
    return sonuc


def varyantlari_uret(sureler: list[float], oranlar: list[float]) -> list[tuple[float, float]]:
    if len(set(sureler)) < 3 or len(set(oranlar)) < 3:
        raise ValueError("Her göz eşiği için en az üç farklı değer gerekir")
    if any(not 0 < s < float("inf") for s in sureler):
        raise ValueError("Kapanma süreleri sonlu ve pozitif olmalı")
    if any(not 0 < p < 1 for p in oranlar):
        raise ValueError("PERCLOS eşikleri 0–1 arasında olmalı")
    return list(itertools.product(sorted(set(sureler)), sorted(set(oranlar))))


def sec(sonuclar: list[dict]) -> dict:
    """Önceden tanımlı seçim: yanlış alarm <=1; yakalama, ayrım, az alarm.

    Eşitlikte başlangıç (1.5 s, .15) değerine en yakın aday korunur.
    Hiçbiri alarm sınırını sağlamazsa başarı varmış gibi eşik seçilmez.
    """
    uygun = [
        s
        for s in sonuclar
        if s["metrikler"]["yanlis_alarm_10dk"] is not None
        and s["metrikler"]["yanlis_alarm_10dk"] <= 1
    ]
    if not uygun:
        raise ValueError("Hiçbir aday yanlış alarm hedefini karşılamadı; otomatik seçim yok")

    def anahtar(s):
        m = s["metrikler"]
        return (
            m["uykulu_yakalama"],
            m["kisi_ici_ayrim"],
            -m["yanlis_alarm_10dk"],
            -(abs(s["uzun_kapanma_s"] - 1.5) + abs(s["perclos_esik"] - 0.15)),
        )

    return max(uygun, key=anahtar)


def dene(klasor: str, kisiler: set[int], ayar, sure: float, oran: float) -> dict:
    yeni = replace(
        ayar, goz_isaret=replace(ayar.goz_isaret, uzun_kapanma_s=sure, perclos_esik=oran)
    )
    sonuc, _, sorun = toplu.calistir(Path(klasor), kisiler, yeni, fps=15)
    if sorun or len(sonuc) != 3 * len(kisiler):
        raise ValueError(f"Eksik ölçüm: {len(sonuc)} video, sorunlar={sorun}")
    return {
        "uzun_kapanma_s": sure,
        "perclos_esik": oran,
        "videolar": len(sonuc),
        "katilimcilar": len(kisiler),
        "metrikler": olcutler(sonuc),
    }


def eye_guncelle(yol: Path, secilen: dict) -> None:
    s = yol.read_text(encoding="utf-8")
    for alan in ("uzun_kapanma_s", "perclos_esik"):
        s, adet = re.subn(rf"(?m)^{alan}\s*=.*$", f"{alan} = {secilen[alan]}", s)
        if adet != 1:
            raise ValueError(f"Tek bir [eye] ayarı bekleniyor: {alan}")
    s = s.replace(
        "# G3 işaret eşikleri; G5 seçimi henüz yapılmadı.",
        "# G5: Fold1–2 ile seçildi; Fold3 yalnızca kontrol için kullanıldı.",
    )
    yol.write_text(s, encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--veri", type=Path, default=KOK / "data/parquet")
    p.add_argument("--cikti", type=Path, default=KOK / "data/reports/G5/goz")
    p.add_argument("--sureler", type=float, nargs="+", default=[1.0, 1.5, 2.0])
    p.add_argument("--oranlar", type=float, nargs="+", default=[0.05, 0.10, 0.15])
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--kontrol", action="store_true", help="Seçim kaydedilince Fold3'te kontrol et")
    p.add_argument(
        "--uygula", action="store_true", help="Seçilen iki göz eşiğini config.toml'a yaz"
    )
    a = p.parse_args(argv)
    varyantlar = varyantlari_uret(a.sureler, a.oranlar)
    if not 1 <= a.workers <= 6:
        raise ValueError("workers 1–6 arasında olmalı")
    bolmeler = splits_oku()
    ayar_kisiler = set(bolmeler["ayar"])
    if ayar_kisiler != set(range(1, 25)) or set(bolmeler["kontrol"]) != set(range(25, 37)):
        raise ValueError("Beklenen Fold1/Fold2/Fold3 kişi bölmeleri değişmiş")
    # Yalnızca Fold1 ve Fold2 burada okunur. Fold3 kontrol aşamasına kadar açılmaz.
    kaynak = []
    for fold, kisiler in [(1, set(range(1, 13))), (2, set(range(13, 25)))]:
        kaynak.extend(
            manifest(a.veri / f"Fold{fold}", fold, kisiler, KOK / f"labels/Fold{fold}.csv")
        )
    a.cikti.mkdir(parents=True, exist_ok=True)
    flat = a.cikti / "ayar_girdileri"
    flat.mkdir(exist_ok=True)
    for f in kaynak:
        hedef = flat / f["name"]
        source = a.veri / ("Fold1" if f["name"].startswith("F1_") else "Fold2") / f["name"]
        if not hedef.exists():
            hedef.hardlink_to(source.resolve())
        if hashlib.sha256(hedef.read_bytes()).hexdigest() != f["sha256"]:
            raise ValueError(f"Eski/farklı deney girdisi: {hedef.name}")
    ayar = toplu.ayarlari_oku()
    rapor = {
        "git_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=KOK, text=True
        ).strip(),
        "config_sha256": hashlib.sha256((KOK / "config.toml").read_bytes()).hexdigest(),
        "fps": 15,
        "kaynak": kaynak,
        "fold4_kullanildi": False,
        "denemeler": [],
        "secim_kurali": "alarm<=1; yakalama, ayrım, az alarm; eşitlikte başlangıca yakınlık",
    }
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        jobs = [pool.submit(dene, str(flat), ayar_kisiler, ayar, s, o) for s, o in varyantlar]
        for job in as_completed(jobs):
            r = job.result()
            rapor["denemeler"].append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
    rapor["denemeler"].sort(key=lambda d: (d["uzun_kapanma_s"], d["perclos_esik"]))
    rapor["secilen"] = sec(rapor["denemeler"])
    # Seçim Fold3'e bakmadan kalıcılaştırılır.
    sonuc_yol = a.cikti / "ayar_denemeleri.json"
    sonuc_yol.write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.kontrol:
        kisiler = set(bolmeler["kontrol"])
        mf = manifest(a.veri / "Fold3", 3, kisiler, KOK / "labels/Fold3.csv")
        r = rapor["secilen"]
        kontrol = dene(str(a.veri / "Fold3"), kisiler, ayar, r["uzun_kapanma_s"], r["perclos_esik"])
        (a.cikti / "fold3_kontrol.json").write_text(
            json.dumps(
                {
                    "secilen": r,
                    "kontrol": kontrol,
                    "kaynak": mf,
                    "esikler_kontrole_gore_degistirilmedi": True,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("FOLD3_KONTROL", json.dumps(kontrol, ensure_ascii=False), flush=True)
    if a.uygula:
        eye_guncelle(KOK / "config.toml", rapor["secilen"])
    print("G5_RAPOR", sonuc_yol, flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
