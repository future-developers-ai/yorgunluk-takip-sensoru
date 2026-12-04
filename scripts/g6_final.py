"""G6: ayar dalları main'e girdikten sonra eşikleri dondur ve Fold4'ü bir kez ölç."""

import argparse
import hashlib
import json
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval import toplu  # noqa: E402
from eval.hedefler import HEDEFLER, gecti_mi  # noqa: E402
from eval.olcutler import olcutler  # noqa: E402
from scripts.g5_goz import manifest  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
GEREKLI_DALLAR = (
    "origin/goz",
    "origin/behlul/g4-toplu-calistirici",
    "origin/bas/g5-bas-ayari",
    "origin/agiz/g5-esneme-ayari",
)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=KOK, text=True).strip()


def config_ozeti(yol: Path) -> str:
    """Satır sonu ve yorumlardan bağımsız, dondurulacak ayar değerlerinin özeti."""
    veri = tomllib.loads(yol.read_text(encoding="utf-8"))
    return hashlib.sha256(
        json.dumps(veri, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def hazirlik() -> dict:
    """Fold4'ü açmadan Git ve G5 ön koşullarını denetler."""
    sorunlar = []
    if git("status", "--porcelain"):
        sorunlar.append("Çalışma dizini temiz değil")
    if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
        sorunlar.append("Çalışılan commit güncel origin/main değil")
    for dal in GEREKLI_DALLAR:
        r = subprocess.run(
            ["git", "merge-base", "--is-ancestor", dal, "origin/main"], cwd=KOK, capture_output=True
        )
        if r.returncode:
            sorunlar.append(f"Ayar/entegrasyon dalı main içinde değil: {dal}")
    rapor_yol = KOK / "docs/goz/G5-sonuclar.json"
    if not rapor_yol.exists():
        sorunlar.append("G5 seçimi ve Fold3 kontrol raporu yok")
    else:
        rapor = json.loads(rapor_yol.read_text(encoding="utf-8"))
        if rapor.get("son_config_sha256") != config_ozeti(KOK / "config.toml"):
            sorunlar.append("Ayarlar G5 kontrolünde kullanılan değerlerden farklı")
        if not rapor.get("fold3_kontrol"):
            sorunlar.append("Seçilen göz eşiğinin Fold3 kontrolü yok")
    return {
        "hazir": not sorunlar,
        "sorunlar": sorunlar,
        "head": git("rev-parse", "HEAD"),
        "main": git("rev-parse", "origin/main"),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--calistir", action="store_true", help="Koşullar sağlanırsa gerçek final testi başlat"
    )
    p.add_argument("--veri", type=Path, default=KOK / "data/parquet/Fold4")
    p.add_argument("--cikti", type=Path, default=KOK / "data/reports/G6")
    a = p.parse_args(argv)
    durum = hazirlik()
    print(json.dumps(durum, ensure_ascii=False, indent=2))
    if not a.calistir:
        return 0 if durum["hazir"] else 2
    if not durum["hazir"]:
        raise RuntimeError("G6 ön koşulları sağlanmadı; Fold4 açılmadı")
    # Envanter eksikse etiketi/test hakkını tüketme; içerik henüz açılmaz.
    beklenen = {f"F4_kisi{k:02d}_{c}.parquet" for k in range(37, 49) for c in (0, 5, 10)}
    if {p.name for p in a.veri.glob("*.parquet")} != beklenen:
        raise RuntimeError("Fold4 dosya envanteri eksik veya farklı; final başlatılmadı")
    if not (KOK / "labels/Fold4.csv").exists():
        raise RuntimeError("Fold4 etiket dosyası yok; final başlatılmadı")
    a.cikti.mkdir(parents=True, exist_ok=True)
    # Kilit yolu --cikti değiştirerek aşılamaz.
    kilit = KOK / "data/reports/G6/final_test_kaydi.json"
    kilit.parent.mkdir(parents=True, exist_ok=True)
    if kilit.exists():
        raise RuntimeError("Final test daha önce başlatılmış; ikinci kez çalıştırılamaz")
    config_sha = config_ozeti(KOK / "config.toml")
    tags = git("tag", "--list", "v0.1")
    if tags:
        raise RuntimeError("v0.1 zaten var; final ölçüm otomatik olarak yeniden başlatılmaz")
    subprocess.run(
        ["git", "tag", "-a", "v0.1", "-m", f"Frozen thresholds: {config_sha}"],
        cwd=KOK,
        check=True,
    )
    subprocess.run(["git", "push", "origin", "v0.1"], cwd=KOK, check=True)
    kayit = {
        "baslangic_utc": datetime.now(timezone.utc).isoformat(),
        "commit": durum["head"],
        "config_sha256": config_sha,
        "tag": "v0.1",
        "durum": "baslatildi",
    }
    # İlk Fold4 okumasından önce atomik kayıt; başarısızlıkta da silinmez.
    with open(kilit, "x", encoding="utf-8") as f:
        json.dump(kayit, f, ensure_ascii=False, indent=2)
    kisiler = set(toplu.splits_oku()["test"])
    if kisiler != set(range(37, 49)):
        raise ValueError("Fold4 kişi bölmesi değişmiş")
    mf = manifest(a.veri, 4, kisiler, KOK / "labels/Fold4.csv")
    sonuc, _, sorunlar = toplu.calistir(a.veri, kisiler, toplu.ayarlari_oku(), fps=15)
    if sorunlar or len(sonuc) != 36:
        raise RuntimeError(f"Final ölçüm eksik: {len(sonuc)} video, {len(sorunlar)} sorun")
    if config_ozeti(KOK / "config.toml") != config_sha:
        raise RuntimeError("Dondurulmuş config ölçüm sırasında değişmiş")
    m = olcutler(sonuc)
    kayit.update({"durum": "tamamlandi", "metrikler": m, "kaynak": mf, "videolar": len(sonuc)})
    kilit.write_text(json.dumps(kayit, ensure_ascii=False, indent=2), encoding="utf-8")
    satirlar = [
        "# G6 final test sonucu",
        "",
        f"Commit: `{durum['head']}`; etiket: `v0.1`.",
        "",
        "| Ölçüt | Ölçülen | Hedef | Sonuç |",
        "|---|---|---|---|",
    ]
    for key, (ad, yon, hedef) in HEDEFLER.items():
        deger = m[key]
        sonuc_metni = {True: "ulaşıldı", False: "ulaşılamadı", None: "yalnızca raporlanır"}[
            gecti_mi(key, deger)
        ]
        hedef_metni = f"{yon} {hedef}" if yon else "raporlanır"
        satirlar.append(f"| {ad} | {deger} | {hedef_metni} | {sonuc_metni} |")
    satirlar += [
        "",
        "Webcam hızı ve uyarı gecikmesi parquet ölçümünden çıkarılamaz;",
        "Casım'ın gerçek canlı demo ölçümleri ayrıca raporlanmalıdır.",
    ]
    (a.cikti / "sonuc.md").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("Final tamamlandı. Eşikleri değiştirmeyin. Rapor:", a.cikti / "sonuc.md")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
