"""Operatör paneli için JSON Lines çıktısı (ClickUp G4).

Her durum değişiminde, yeni uyarı üretildiğinde ve `config.toml` içindeki
`[uyari].json_periyot_s` (varsayılan 1 sn) periyodunda tek satır UTF-8 JSON
üretir. Biçim `docs/panel-arayuzu.md` ve `docs/sozlesme.md` ile uyumludur.
"""

from collections.abc import Iterable
import json
from pathlib import Path
from typing import TextIO

from app.alert import UyariYoneticisi
from contracts import Decision
from yorgunluk.config import UyariAyari, uyari_ayari_oku

PANEL_ALANLARI = ("t_s", "durum", "neden", "uyari")


def json_satiri(kayit: dict) -> str:
    """Tek bir panel kaydını UTF-8 tek satır JSON metnine çevirir."""
    eksik = [alan for alan in PANEL_ALANLARI if alan not in kayit]
    if eksik:
        raise ValueError(f"JSON kaydında eksik alan(lar): {', '.join(eksik)}")
    if not isinstance(kayit["uyari"], bool):
        raise ValueError("uyari alanı boolean olmalı")
    duzenli = {
        "t_s": float(kayit["t_s"]),
        "durum": str(kayit["durum"]),
        "neden": str(kayit["neden"]),
        "uyari": kayit["uyari"],
    }
    return json.dumps(duzenli, ensure_ascii=False, allow_nan=False)


class PanelCiktisi:
    """Karar akışından durum değişimlerinde ve saniyede bir JSON kaydı üretir."""

    def __init__(
        self,
        ayar: UyariAyari | None = None,
        *,
        akis: TextIO | None = None,
    ) -> None:
        self.ayar = ayar if ayar is not None else uyari_ayari_oku()
        self.uyari_yoneticisi = UyariYoneticisi(self.ayar)
        self._akis = akis
        self._son_durum: str | None = None
        self._son_yazim_t: float | None = None

    def isle(self, karar: Decision) -> dict | None:
        """Kararı işler; yazım koşulu sağlanıyorsa kaydı döndürür (ve akışa yazar)."""
        uyari = self.uyari_yoneticisi.degerlendir(karar)
        yeni_uyari = uyari is not None
        durum_degisti = self._son_durum is None or karar.durum != self._son_durum
        periyot_doldu = (
            self._son_yazim_t is None
            or (karar.t_s - self._son_yazim_t) >= self.ayar.json_periyot_s - 1e-9
        )

        if not (durum_degisti or yeni_uyari or periyot_doldu):
            return None

        self._son_durum = karar.durum
        self._son_yazim_t = karar.t_s
        guncel = Decision(
            t_s=karar.t_s,
            durum=karar.durum,
            baslangic_s=karar.baslangic_s,
            neden=karar.neden,
            uyari=yeni_uyari,
        )
        kayit = guncel.json_kaydi()
        if self._akis is not None:
            self._akis.write(json_satiri(kayit) + "\n")
            self._akis.flush()
        return kayit


def kararlardan_json_kayitlari(
    kararlar: Iterable[Decision],
    ayar: UyariAyari | None = None,
) -> list[dict]:
    """Toplu karar akışından `eval/olcutler.py` uyumlu JSON kayıt listesi üretir."""
    cikti = PanelCiktisi(ayar)
    kayitlar: list[dict] = []
    for karar in kararlar:
        kayit = cikti.isle(karar)
        if kayit is not None:
            kayitlar.append(kayit)
    return kayitlar


def jsonl_yaz(kayitlar: Iterable[dict], yol: Path) -> None:
    """Kayıt listesini UTF-8 JSON Lines (`.jsonl`) dosyasına yazar."""
    hedef = Path(yol)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    with open(hedef, "w", encoding="utf-8") as dosya:
        for kayit in kayitlar:
            dosya.write(json_satiri(kayit) + "\n")
