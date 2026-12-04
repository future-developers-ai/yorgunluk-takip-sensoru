"""Toplu çalıştırıcı ve ölçüm (ClickUp G4).

`.parquet` dosyalarını sırasıyla ölçüm → işaret → karar → uyarı hattından geçirir,
her video için panel kayıtlarını (`cikti.jsonl` biçimi) üretir ve başarı hedefleri
tablosunu doldurur.

Kurallar:
- Veri 15 kare/sn'ye indirilir (kare atlanır; zaman kaynaktan gelir).
- Göz ve baş kalibrasyonu, kişinin sınıf 0 videosunun ilk 60 saniyesinden alınır
  ve aynı kişinin 5 ve 10 videolarına aktarılır. Bu 60 saniye ölçüme katılmaz.
- `--split kontrol` ve `--split test` yazılı onay ister. Bu iki bölmede video
  bazında döküm yazılmaz, yalnızca toplu tablo basılır.
- Baş düşmesi işareti, kalibre baş açısı/hızı ve göz ölçümüyle aynı hatta üretilir.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.output import PanelCiktisi, jsonl_yaz
from eval.hedefler import tablo
from eval.olcutler import VideoSonucu, olcutler
from features.eye import GozAyari, GozOlcer, ayar_oku as goz_ayari_oku
from features.head import VERI_SETI_KALIBRASYON_S, BasOlcer
from features.mouth import AgizOlcer
from features.visibility import GorunurlukOlcer
from rules.bas_dusmesi import BasAyari, bas_ayari_oku, bas_dusmesi_isareti
from rules.belirsiz import BelirsizAyari, belirsiz_oyu, ayar_oku as belirsiz_ayari_oku
from rules.esneme_isareti import esneme_isareti
from rules.goz_isaretleri import GozIsaretAyari, goz_isaretleri, ayar_oku as goz_isaret_ayari_oku
from rules.karar import KararAyari, KararVerici, ayar_oku as karar_ayari_oku
from scripts.check_splits import oku as splits_oku
from src.sozlesme import BLENDSHAPE_ADLARI, MATRIS_SUTUNLARI, dogrula
from yorgunluk.config import (
    AgizAyari,
    UyariAyari,
    VisibilityAyari,
    agiz_ayari_oku,
    bolum_oku,
    uyari_ayari_oku,
)

KOK = Path(__file__).resolve().parent.parent
HEDEF_FPS = 15.0
AD_DESENI = re.compile(r"^F(?P<fold>\d+)_kisi(?P<kisi>\d+)_(?P<sinif>\d+)\.parquet$")
ONAY_IFADELERI = {
    "kontrol": "EŞİKLER DONDURULDU, KONTROL ÇALIŞSIN",
    "test": "EŞİKLER DONDURULDU, FOLD4 BİR KEZ ÇALIŞSIN",
}


@dataclass(frozen=True)
class Ayarlar:
    goz: GozAyari
    goz_isaret: GozIsaretAyari
    karar: KararAyari
    belirsiz: BelirsizAyari
    agiz: AgizAyari
    gorunurluk: VisibilityAyari
    uyari: UyariAyari
    bas: BasAyari


def ayarlari_oku() -> Ayarlar:
    """Tüm eşikleri config.toml'dan bir kez okur (kare başına dosya okunmaz)."""
    return Ayarlar(
        goz=goz_ayari_oku(),
        goz_isaret=goz_isaret_ayari_oku(),
        karar=karar_ayari_oku(),
        belirsiz=belirsiz_ayari_oku(),
        agiz=agiz_ayari_oku(),
        gorunurluk=bolum_oku("visibility", VisibilityAyari),
        uyari=uyari_ayari_oku(),
        bas=bas_ayari_oku(),
    )


@dataclass(frozen=True)
class Kalibrasyon:
    """Kişinin sınıf 0 videosundan çıkan, diğer videolara aktarılan değerler."""

    acik_goz_skor: float
    notr_acilar: tuple[float, float, float]


def yeniden_ornekle(df: pd.DataFrame, fps: float) -> pd.DataFrame:
    """Her 1/fps saniyelik aralıktan ilk kareyi tutar. fps <= 0 ise dokunmaz."""
    if fps <= 0 or len(df) < 2:
        return df
    t = df["t_s"].to_numpy(dtype=float)
    kutu = np.floor((t - t[0]) * fps + 1e-9).astype(np.int64)
    return df.loc[~pd.Series(kutu, index=df.index).duplicated().to_numpy()]


def isaretleri_uret(fg, fa, ayar: Ayarlar, bas_olcumu=None) -> list:
    """O karenin göz, ağız ve kalibre baş düşmesi işaretleri."""
    isaretler = goz_isaretleri(fg, ayar.goz_isaret)
    esneme = esneme_isareti(fa, ayar.agiz, ayar.gorunurluk)
    if esneme is not None:
        isaretler.append(esneme)
    if bas_olcumu is not None:
        bas_isareti = bas_dusmesi_isareti(
            bas_olcumu.t_s,
            bas_olcumu.yuz_var,
            bas_olcumu.pitch_deg,
            bas_olcumu.pitch_hizi_deg_s,
            fg.goz_kapali_skor if fg is not None else None,
            fg.parlaklik if fg is not None else None,
            ayar.bas,
            ayar.gorunurluk,
        )
        if bas_isareti is not None:
            isaretler.append(bas_isareti)
    return isaretler


def video_isle(
    df: pd.DataFrame, sinif: int, kal: Kalibrasyon | None, ayar: Ayarlar
) -> tuple[list[dict], float, Kalibrasyon | None]:
    """Tek videoyu işler. (panel kayıtları, ölçüme katılan süre, çıkan kalibrasyon).

    Sınıf 0'da ilk kalibrasyon süresi boyunca ölçüm hattı çalışır ama panel kaydı
    yazılmaz. Sınıf 5 ve 10'da `kal` zorunludur.
    """
    t = df["t_s"].to_numpy(dtype=float)
    yuz = df["yuz_var"].to_numpy(dtype=bool)
    sol = df["eyeBlinkLeft"].to_numpy(dtype=float)
    sag = df["eyeBlinkRight"].to_numpy(dtype=float)
    jaw = df["jawOpen"].to_numpy(dtype=float)
    parlaklik = df["parlaklik"].to_numpy(dtype=float)
    matrisler = df[MATRIS_SUTUNLARI].to_numpy(dtype=float)

    if sinif == 0:
        goz = GozOlcer(ayar.goz, mod="veri_seti")
        bas = BasOlcer(kalibrasyon_s=VERI_SETI_KALIBRASYON_S)
        kesme = float(t[0]) + ayar.goz.kalibrasyon_veri_s
    else:
        if kal is None:
            raise ValueError("kişinin kalibrasyonu yok (sınıf 0 videosu eksik ya da işlenemedi)")
        goz = GozOlcer(ayar.goz, mod="veri_seti", acik_goz_skor=kal.acik_goz_skor)
        bas = BasOlcer(notr_acilar=kal.notr_acilar)
        kesme = float(t[0])

    agiz = AgizOlcer(ayar.agiz)
    gorunurluk = GorunurlukOlcer()
    karar = KararVerici(ayar.karar)
    panel = PanelCiktisi(ayar.uyari)
    kayitlar: list[dict] = []

    for i in range(len(t)):
        zaman, var = float(t[i]), bool(yuz[i])
        g = gorunurluk.guncelle(zaman, var, parlaklik[i])
        fg = goz.guncelle(
            zaman,
            var,
            float(sol[i]) if var else None,
            float(sag[i]) if var else None,
            float(parlaklik[i]),
        )
        fa = agiz.guncelle(zaman, var, float(jaw[i]) if var else None, float(parlaklik[i]))
        b = bas.guncelle(zaman, var, matrisler[i].reshape(4, 4) if var else None)
        k = karar.guncelle(
            zaman, isaretleri_uret(fg, fa, ayar, b), belirsiz_oyu(g, b.yaw_deg, ayar.belirsiz)
        )
        if zaman >= kesme:
            kayit = panel.isle(k)
            if kayit is not None:
                kayitlar.append(kayit)

    sure = float(t[-1]) - kayitlar[0]["t_s"] if kayitlar else 0.0
    yeni = None
    if sinif == 0 and goz.acik_goz_skor is not None and bas.kalibre_mi:
        yeni = Kalibrasyon(goz.acik_goz_skor, tuple(bas.notr_acilar))
    return kayitlar, sure, yeni


def _parquet_oku(yol: Path, fps: float) -> pd.DataFrame:
    df = pd.read_parquet(yol)
    dogrula(df)
    eksik = [a for a in ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen") if a not in BLENDSHAPE_ADLARI]
    if eksik:  # sözleşme değişirse sessizce yanlış sütun okumayalım
        raise ValueError(f"Sözleşmede beklenen blendshape yok: {eksik}")
    return yeniden_ornekle(df.reset_index(drop=True), fps)


def calistir(
    parquet_klasoru: Path,
    katilimcilar: set[int],
    ayar: Ayarlar,
    fps: float = HEDEF_FPS,
) -> tuple[list[VideoSonucu], dict[str, list[dict]], list[dict]]:
    """Seçili katılımcıların tüm videolarını işler.

    Dönüş: (VideoSonucu listesi, video adı -> panel kayıtları, atlanan/hatalı videolar).
    """
    gruplar: dict[int, dict[int, Path]] = {}
    for yol in sorted(Path(parquet_klasoru).glob("*.parquet")):
        esle = AD_DESENI.match(yol.name)
        if esle is None or int(esle["kisi"]) not in katilimcilar:
            continue
        sinif = int(esle["sinif"])
        if sinif in (0, 5, 10):
            gruplar.setdefault(int(esle["kisi"]), {})[sinif] = yol

    sonuclar: list[VideoSonucu] = []
    kayitlar_ad: dict[str, list[dict]] = {}
    sorunlar: list[dict] = []
    for kisi, videolar in sorted(gruplar.items()):
        kal: Kalibrasyon | None = None
        for sinif in sorted(videolar):  # 0 önce: kalibrasyon ondan gelir
            yol = videolar[sinif]
            try:
                kayit, sure, yeni = video_isle(_parquet_oku(yol, fps), sinif, kal, ayar)
            except (ValueError, OSError) as hata:
                sorunlar.append({"video": yol.name, "neden": str(hata)})
                continue
            if sinif == 0:
                kal = yeni
                if yeni is None:
                    sorunlar.append({"video": yol.name, "neden": "kalibrasyon tamamlanamadı"})
                    continue
            if not kayit:
                sorunlar.append({"video": yol.name, "neden": "ölçüme katılan kayıt yok"})
                continue
            sonuclar.append(VideoSonucu(kisi, sinif, sure, kayit))
            kayitlar_ad[yol.stem] = kayit
    return sonuclar, kayitlar_ad, sorunlar


def _config_ozeti() -> str:
    return hashlib.sha256((KOK / "config.toml").read_bytes()).hexdigest()[:12]


def _gunluk_yolu(cikti: Path) -> Path:
    return cikti / "calistirmalar.log"


def _onceki_calistirmalar(cikti: Path, split: str) -> list[dict]:
    yol = _gunluk_yolu(cikti)
    if not yol.exists():
        return []
    satirlar = [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]
    return [s for s in satirlar if s.get("split") == split]


def onay_al(split: str, girdi) -> bool:
    """kontrol ve test için yazılı onay ister. Etkileşimsiz ortamda reddeder."""
    if split == "ayar":
        return True
    if not sys.stdin.isatty() and girdi is input:
        print("Bu bölme yazılı onay ister; etkileşimsiz çalıştırılamaz.", file=sys.stderr)
        return False
    ifade = ONAY_IFADELERI[split]
    print(f"'{split}' bölmesi çalıştırılacak. Eşikler dondurulmadıysa durun.")
    print(f"Devam etmek için aynen yazın: {ifade}")
    return girdi("> ").strip() == ifade


def main(argv: list[str] | None = None, girdi=input) -> int:
    p = argparse.ArgumentParser(description="Toplu çalıştırıcı ve ölçüm (G4)")
    p.add_argument("--split", required=True, choices=["ayar", "kontrol", "test"])
    p.add_argument("--parquet", type=Path, default=KOK / "data" / "parquet")
    p.add_argument("--cikti", type=Path, default=KOK / "cikti")
    p.add_argument("--fps", type=float, default=HEDEF_FPS, help="0 = kare atlama")
    p.add_argument("--katilimci", type=int, nargs="*", help="yalnızca bu katılımcılar")
    p.add_argument("--zorla", action="store_true", help="test bölmesini ikinci kez çalıştır")
    a = p.parse_args(argv)

    if a.split == "test" and _onceki_calistirmalar(a.cikti, "test") and not a.zorla:
        print(
            "Test bölmesi daha önce çalıştırılmış; yeniden çalıştırma reddedildi.", file=sys.stderr
        )
        return 2
    if not onay_al(a.split, girdi):
        print("Onay verilmedi, çalıştırılmadı.", file=sys.stderr)
        return 2

    secili = set(splits_oku()[a.split])
    if a.katilimci:
        secili &= set(a.katilimci)
    ayar = ayarlari_oku()
    sonuclar, kayitlar, sorunlar = calistir(a.parquet, secili, ayar, a.fps)
    if not sonuclar:
        print(f"'{a.split}' için işlenecek parquet bulunamadı: {a.parquet}", file=sys.stderr)
        for s in sorunlar:
            print(f"  {s['video']}: {s['neden']}", file=sys.stderr)
        return 1

    if a.split == "ayar":  # kontrol ve test için video bazında döküm yazılmaz
        klasor = a.cikti / a.split
        for ad, kayit in kayitlar.items():
            jsonl_yaz(kayit, klasor / f"{ad}.jsonl")
        meta = [
            {"video": ad, "katilimci": s.katilimci, "sinif": s.sinif, "sure_s": round(s.sure_s, 3)}
            for ad, s in zip(kayitlar, sonuclar)
        ]
        (klasor / "meta.json").write_text(
            json.dumps(
                {"fps": a.fps, "videolar": meta, "sorunlar": sorunlar}, ensure_ascii=False, indent=1
            ),
            encoding="utf-8",
        )

    metrikler = olcutler(sonuclar)
    print(
        f"Bölme: {a.split} | {len({s.katilimci for s in sonuclar})} katılımcı, "
        f"{len(sonuclar)} video, {len(sorunlar)} atlanan | {a.fps:g} kare/sn"
    )
    print(tablo(metrikler))
    if a.split == "ayar":
        for s in sorunlar:
            print(f"  atlandı: {s['video']}: {s['neden']}")
    else:
        print(f"  ({len(sorunlar)} video atlandı; ayrıntı kontrol/test bölmesinde yazılmaz)")

    a.cikti.mkdir(parents=True, exist_ok=True)
    with open(_gunluk_yolu(a.cikti), "a", encoding="utf-8") as gunluk:
        gunluk.write(
            json.dumps(
                {
                    "split": a.split,
                    "zaman": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "fps": a.fps,
                    "config": _config_ozeti(),
                    "videolar": len(sonuclar),
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    return 0
