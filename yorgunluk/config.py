"""Ortak config.toml okuyucu ve doğrulayıcı (yorgunluk/config.py).

Ayar dosyasında eksik bölüm, eksik alan veya geçersiz değer varsa
anlaşılır ValueError / FileNotFoundError üretir.
"""

from dataclasses import dataclass, fields
from math import isfinite
from pathlib import Path
from typing import TypeVar
import tomllib

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"
T = TypeVar("T")


@dataclass(frozen=True)
class AgizAyari:
    """config.toml içindeki [mouth] bölümü."""

    jaw_esik: float  # 0–1 arası jawOpen skoru; bunun üstü açık ağız sayılır
    min_sure_s: float  # esneme sayılması için kesintisiz açık kalma süresi (sn)
    pencere_dk: float  # esnemelerin sayıldığı zaman penceresi (dakika)
    sik_esneme_esik: int  # pencerede en az kaç esneme işaret üretir

    def __post_init__(self) -> None:
        if not isfinite(self.jaw_esik) or not 0 < self.jaw_esik < 1:
            raise ValueError("[mouth].jaw_esik sonlu ve (0, 1) aralığında olmalı")
        for ad in ("min_sure_s", "pencere_dk"):
            deger = getattr(self, ad)
            if not isfinite(deger) or deger <= 0:
                raise ValueError(f"[mouth].{ad} sonlu ve pozitif olmalı")
        if isinstance(self.sik_esneme_esik, bool) or not isinstance(self.sik_esneme_esik, int):
            raise ValueError("[mouth].sik_esneme_esik tam sayı olmalı")
        if self.sik_esneme_esik < 1:
            raise ValueError("[mouth].sik_esneme_esik en az 1 olmalı")


@dataclass(frozen=True)
class UyariAyari:
    """config.toml içindeki [uyari] bölümü."""

    bekleme_s: float  # aynı uyarının tekrar etmemesi için bekleme süresi (sn)
    json_periyot_s: float  # panel JSON satırı yazım periyodu (sn)

    def __post_init__(self) -> None:
        if not isfinite(self.bekleme_s) or self.bekleme_s < 0:
            raise ValueError("[uyari].bekleme_s sonlu ve >= 0 olmalı")
        if not isfinite(self.json_periyot_s) or self.json_periyot_s <= 0:
            raise ValueError("[uyari].json_periyot_s sonlu ve pozitif olmalı")


@dataclass(frozen=True)
class VisibilityAyari:
    """config.toml içindeki [visibility] bölümü."""

    yuz_kayip_s: float  # saniye
    parlaklik_esik: float  # gri ton ortalaması, 0–255
    yaw_esik_derece: float  # derece

    def __post_init__(self) -> None:
        if not isfinite(self.yuz_kayip_s) or self.yuz_kayip_s < 0:
            raise ValueError("[visibility].yuz_kayip_s sonlu ve >= 0 olmalı")
        if not isfinite(self.parlaklik_esik) or not 0 <= self.parlaklik_esik <= 255:
            raise ValueError("[visibility].parlaklik_esik [0, 255] aralığında olmalı")
        if not isfinite(self.yaw_esik_derece) or self.yaw_esik_derece <= 0:
            raise ValueError("[visibility].yaw_esik_derece sonlu ve pozitif olmalı")


@dataclass(frozen=True)
class Ayarlar:
    """config.toml içindeki doğrulanmış sistem ayarları."""

    mouth: AgizAyari
    uyari: UyariAyari
    visibility: VisibilityAyari


def _toml_yukle(yol: Path) -> dict:
    dosya_yolu = Path(yol)
    if not dosya_yolu.exists():
        raise FileNotFoundError(f"Ayar dosyası bulunamadı: {dosya_yolu}")
    with open(dosya_yolu, "rb") as dosya:
        return tomllib.load(dosya)


def bolum_oku(bolum: str, sinif: type[T], yol: Path = CONFIG) -> T:
    """Ayar dosyasından tek bir bölümü okur ve eksik/hatalı alanları bildirir."""
    veri = _toml_yukle(yol)
    if bolum not in veri or not isinstance(veri[bolum], dict):
        raise ValueError(f"Ayar dosyasında [{bolum}] bölümü eksik: {yol}")
    ham_bolum = veri[bolum]
    beklenen = [alan.name for alan in fields(sinif)]
    eksik = [ad for ad in beklenen if ad not in ham_bolum]
    if eksik:
        raise ValueError(
            f"[{bolum}] bölümünde eksik ayar(lar): {', '.join(eksik)}"
        )
    secilen = {ad: ham_bolum[ad] for ad in beklenen}
    return sinif(**secilen)


def agiz_ayari_oku(yol: Path = CONFIG) -> AgizAyari:
    """[mouth] bölümünü okur."""
    return bolum_oku("mouth", AgizAyari, yol)


def uyari_ayari_oku(yol: Path = CONFIG) -> UyariAyari:
    """[uyari] bölümünü okur."""
    return bolum_oku("uyari", UyariAyari, yol)


def ayar_oku(yol: Path = CONFIG) -> Ayarlar:
    """config.toml dosyasındaki tüm tanımlı bölümleri okur ve doğrular."""
    return Ayarlar(
        mouth=bolum_oku("mouth", AgizAyari, yol),
        uyari=bolum_oku("uyari", UyariAyari, yol),
        visibility=bolum_oku("visibility", VisibilityAyari, yol),
    )
