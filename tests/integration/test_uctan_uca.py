"""Uçtan uca test (ClickUp G4): sahte dizi → işaret → karar → uyarı → JSON.

Gerçek video ya da gerçek veri kullanılmaz. Göz skoru zamanın fonksiyonu olarak
üretilir; hat `eval.toplu.video_isle` ile, üretimde kullanılan modüllerle çalışır.
Beklenen akış: uyanık → hafif uykulu → yorgun → uyanık.
"""

import json

import numpy as np
import pandas as pd

from app.output import json_satiri, jsonl_yaz
from eval import toplu
from src.sozlesme import BLENDSHAPE_ADLARI, DURUMLAR, SUTUNLAR

FPS = 15.0
SURE_S = 200.0
ACIK, KAPALI = 0.1, 0.95

# (başlangıç, bitiş) saniye aralıkları, gözlerin kapalı olduğu yerler.
# 20–50 sn: 1,5 sn'de bir 0,6 sn kapanma; G5'teki 1,0 sn sınırının altında.
# Toplam kapalı süre ve yaklaşık %40 oran korunur; PERCLOS yükselir.
KISA_KAPANMALAR = [(20 + 1.5 * k, 20.6 + 1.5 * k) for k in range(20)]
UZUN_KAPANMA = (62.0, 64.5)  # 2,5 sn kesintisiz → uzun_kapanma (güçlü işaret)


def goz_skoru(t: np.ndarray) -> np.ndarray:
    skor = np.full(t.shape, ACIK)
    for bas, son in [*KISA_KAPANMALAR, UZUN_KAPANMA]:
        skor[(t >= bas) & (t < son)] = KAPALI
    return skor


def sahte_dizi() -> pd.DataFrame:
    n = int(SURE_S * FPS)
    t = np.arange(n) / FPS
    veri = {"t_s": t, "yuz_var": np.ones(n, dtype=bool), "parlaklik": np.full(n, 120.0)}
    for ad in BLENDSHAPE_ADLARI:
        veri[ad] = np.zeros(n)
    skor = goz_skoru(t)
    veri["eyeBlinkLeft"], veri["eyeBlinkRight"] = skor, skor.copy()
    for i in range(4):
        for j in range(4):
            veri[f"m{i}{j}"] = np.full(n, 1.0 if i == j else 0.0)
    return pd.DataFrame(veri)[SUTUNLAR]


def ardisik_durumlar(kayitlar: list[dict]) -> list[str]:
    sira: list[str] = []
    for k in kayitlar:
        if not sira or sira[-1] != k["durum"]:
            sira.append(k["durum"])
    return sira


def alt_dizi_mi(beklenen: list[str], gercek: list[str]) -> bool:
    it = iter(gercek)
    return all(durum in it for durum in beklenen)


def calistir():
    kal = toplu.Kalibrasyon(acik_goz_skor=ACIK, notr_acilar=(0.0, 0.0, 0.0))
    kayitlar, _, _ = toplu.video_isle(sahte_dizi(), 10, kal, toplu.ayarlari_oku())
    return kayitlar


def test_durum_sirasi_uyanik_hafif_yorgun_uyanik():
    sira = ardisik_durumlar(calistir())
    assert alt_dizi_mi(["uyanik", "hafif_uykulu", "yorgun", "uyanik"], sira), sira
    assert sira[0] == "uyanik" and sira[-1] == "uyanik", sira
    assert "belirsiz" not in sira, sira


def test_hafif_uykulu_kisa_kapanmalardan_yorgun_uzun_kapanmadan():
    kayitlar = calistir()
    hafif = [k for k in kayitlar if k["durum"] == "hafif_uykulu"]
    yorgun = [k for k in kayitlar if k["durum"] == "yorgun"]
    assert hafif and yorgun
    # İlk hafif uykulu kısa kapanma döneminde, yorgun ise uzun kapanmadan sonra gelir.
    assert KISA_KAPANMALAR[0][0] < hafif[0]["t_s"] < UZUN_KAPANMA[0]
    assert UZUN_KAPANMA[0] < yorgun[0]["t_s"] < UZUN_KAPANMA[1] + 3.0
    assert "perclos" in hafif[0]["neden"]
    assert "goz_kapali" in yorgun[0]["neden"]


def test_uyarilar_iki_seviyeli_ve_uyanikta_yok():
    kayitlar = calistir()
    uyarili = [k for k in kayitlar if k["uyari"]]
    assert {k["durum"] for k in uyarili} == {"hafif_uykulu", "yorgun"}
    assert all(k["durum"] in ("hafif_uykulu", "yorgun") for k in uyarili)
    assert not any(k["uyari"] for k in kayitlar if k["durum"] == "uyanik")
    assert any(k["durum"] == "yorgun" and k["uyari"] for k in kayitlar)


def test_json_satirlari_gecerli_ve_dosyaya_yazilir(tmp_path):
    kayitlar = calistir()
    for k in kayitlar:
        satir = json.loads(json_satiri(k))
        assert set(satir) == {"t_s", "durum", "neden", "uyari"}
        assert satir["durum"] in DURUMLAR
        assert isinstance(satir["uyari"], bool)
    yol = tmp_path / "cikti.jsonl"
    jsonl_yaz(kayitlar, yol)
    satirlar = yol.read_text(encoding="utf-8").splitlines()
    assert len(satirlar) == len(kayitlar)
    zamanlar = [json.loads(s)["t_s"] for s in satirlar]
    assert zamanlar == sorted(zamanlar)


def test_kayit_en_az_saniyede_bir_yazilir():
    zamanlar = [k["t_s"] for k in calistir()]
    assert max(np.diff(zamanlar)) <= 1.0 + 1.0 / FPS
