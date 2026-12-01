"""G3 göz işaretleri: G2 ölçümlerinden Isaret üretir; durum kararı vermez."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import tomllib

from contracts import Features, Isaret

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class GozIsaretAyari:
    uzun_kapanma_s: float  # saniye; bu süreden uzun kapanma güçlü işaret
    perclos_esik: float  # 0–1; bu orandan yüksek PERCLOS zayıf işaret
    parlaklik_esik: float  # ortak görünürlük eşiği, gri ton ortalaması 0–255

    def __post_init__(self) -> None:
        if not isfinite(self.uzun_kapanma_s) or self.uzun_kapanma_s <= 0:
            raise ValueError("[eye].uzun_kapanma_s sonlu ve pozitif olmalı")
        if not isfinite(self.perclos_esik) or not 0 <= self.perclos_esik <= 1:
            raise ValueError("[eye].perclos_esik sonlu ve 0–1 aralığında olmalı")
        if not isfinite(self.parlaklik_esik) or not 0 <= self.parlaklik_esik <= 255:
            raise ValueError("[visibility].parlaklik_esik sonlu ve 0–255 aralığında olmalı")


def ayar_oku(yol: Path = CONFIG) -> GozIsaretAyari:
    """Göz eşiklerini [eye], ortak karanlık eşiğini [visibility] bölümünden okur.

    Aynı parlaklık tanımı Behlül'ün belirsiz kuralında da kullanılır. Ortak
    ayar okuyucusu ana dala girene kadar bu modül gereken alanları doğrular.
    """
    with open(yol, "rb") as dosya:
        ayarlar = tomllib.load(dosya)
    kaynaklar = {
        "uzun_kapanma_s": ("eye", "uzun_kapanma_s"),
        "perclos_esik": ("eye", "perclos_esik"),
        "parlaklik_esik": ("visibility", "parlaklik_esik"),
    }
    eksik = [
        f"[{bolum}].{alan}"
        for bolum, alan in kaynaklar.values()
        if alan not in ayarlar.get(bolum, {})
    ]
    if eksik:
        raise ValueError(f"Eksik göz işareti ayarları: {', '.join(eksik)}")
    return GozIsaretAyari(**{ad: ayarlar[bolum][alan] for ad, (bolum, alan) in kaynaklar.items()})


def goz_isaretleri(olcum: Features | None, ayar: GozIsaretAyari) -> list[Isaret]:
    """Geçerli ve aydınlık yüz ölçümünden o karede etkin işaretleri döndürür.

    Eşik eşitliği işaret üretmez; ClickUp'taki 'aşarsa/uzun' koşulu uygulanır.
    Kalibrasyondaki None ölçümler ve geçersiz sayılar işaret üretmez. Koşul
    sürerken işaret her karede güncel zamanla yenilenir; uyarı sıklığı ve
    durum geçişleri bu modülün dışında yönetilir.
    """
    if olcum is None or not olcum.yuz_var:
        return []
    parlaklik = olcum.parlaklik
    if (
        parlaklik is None
        or not isfinite(parlaklik)
        or not 0 <= parlaklik <= 255
        or parlaklik < ayar.parlaklik_esik
    ):
        return []
    if not isfinite(olcum.t_s) or olcum.t_s < 0:
        raise ValueError("Göz işaretleri için t_s sonlu ve negatif olmayan olmalı")

    isaretler = []
    sure = olcum.kapali_sure_s
    if sure is not None and isfinite(sure) and sure > ayar.uzun_kapanma_s:
        isaretler.append(
            Isaret(
                ad="uzun_kapanma",
                guc="guclu",
                t_s=olcum.t_s,
                neden=f"goz_kapali_{float(sure)}s",
            )
        )
    perclos = olcum.perclos
    if (
        perclos is not None
        and isfinite(perclos)
        and 0 <= perclos <= 1
        and perclos > ayar.perclos_esik
    ):
        isaretler.append(
            Isaret(
                ad="perclos_yuksek",
                guc="zayif",
                t_s=olcum.t_s,
                neden=f"perclos_{perclos}_esik_{ayar.perclos_esik}",
            )
        )
    return isaretler
