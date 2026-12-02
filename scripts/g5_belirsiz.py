"""G5 belirsiz ayarı denemeleri (yalnızca ayar grubu: katılımcı 1–24).

Kullanım:
    python scripts/g5_belirsiz.py <parquet_klasoru>

Parlaklık eşiği ve yüz kaybı süresi birer birer değiştirilir; her varyant için
belirsiz oranı (nedenlerine bölünmüş) ve ana ölçütler basılır. Parlaklık eşiği
belirsiz kuralı, göz ve ağız kapılarında birlikte değiştirilir (ortak eşik).
config.toml değiştirilmez.
"""

import sys
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval import toplu  # noqa: E402
from eval.olcutler import VideoSonucu, olcutler  # noqa: E402

AYAR_KATILIMCILARI = set(range(1, 25))


def nedenler(video: VideoSonucu) -> dict[str, float]:
    """Belirsiz süresini nedene göre böler (saniye)."""
    kayit = video.kayitlar
    son = kayit[0]["t_s"] + video.sure_s
    sonuc: dict[str, float] = defaultdict(float)
    for i, k in enumerate(kayit):
        if k["durum"] != "belirsiz":
            continue
        dt = (kayit[i + 1]["t_s"] if i + 1 < len(kayit) else son) - k["t_s"]
        for neden in k["neden"].split(";"):
            sonuc[neden] += dt
    return sonuc


def yuzde(x: float | None) -> str:
    return "-" if x is None else f"{x:.1%}"


def main(parquet: Path) -> None:
    taban = toplu.ayarlari_oku()
    kayip0, par0 = taban.belirsiz.yuz_kayip_s, taban.belirsiz.parlaklik_esik
    varyantlar = [
        ("taban", par0, kayip0),
        ("parlaklik 30", 30.0, kayip0),
        ("parlaklik 60", 60.0, kayip0),
        ("yuz kaybi 0.5s", par0, 0.5),
        ("yuz kaybi 2.0s", par0, 2.0),
    ]
    print(f"{'varyant':<16} {'belirsiz%':>9} {'yuz_yok%':>9} {'karanlik%':>9} {'yaw%':>6} "
          f"{'yakalama':>9} {'alarm/10dk':>10} {'ayrim':>6}", flush=True)
    for ad, par, kayip in varyantlar:
        ayar = replace(
            taban,
            belirsiz=replace(taban.belirsiz, parlaklik_esik=par, yuz_kayip_s=kayip),
            goz_isaret=replace(taban.goz_isaret, parlaklik_esik=par),
            gorunurluk=replace(taban.gorunurluk, parlaklik_esik=par),
        )
        sonuc, _, sorun = toplu.calistir(parquet, AYAR_KATILIMCILARI, ayar)
        m = olcutler(sonuc)
        toplam = sum(v.sure_s for v in sonuc)
        ned: dict[str, float] = defaultdict(float)
        for v in sonuc:
            for neden, sn in nedenler(v).items():
                ned[neden] += sn
        atlanan = f"  (atlanan: {len(sorun)})" if sorun else ""
        print(f"{ad:<16} {yuzde(m['belirsiz_orani']):>9} {ned['yuz_yok'] / toplam:>9.2%} "
              f"{ned['karanlik'] / toplam:>9.2%} {ned['bas_asiri_donuk'] / toplam:>6.2%} "
              f"{yuzde(m['uykulu_yakalama']):>9} {m['yanlis_alarm_10dk']:>10.2f} "
              f"{yuzde(m['kisi_ici_ayrim']):>6}{atlanan}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(Path(sys.argv[1]))
