"""G4: zaman pencereli işaret birleştirme ve durum histerezisi."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import tomllib

from contracts import Decision, Isaret, Vote

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class KararAyari:
    isaret_pencere_s: float  # işaretin geçerli kaldığı süre, saniye
    hemen_once_s: float  # yüz kaybında önceki işaretin azami yaşı, saniye
    giris_s: float  # yeni koşulun sürmesi gereken süre (X), saniye
    cikis_s: float  # mevcut koşulun yok olması gereken süre (Y), saniye

    def __post_init__(self) -> None:
        for ad, deger in vars(self).items():
            if isinstance(deger, bool) or not isinstance(deger, (int, float)):
                raise TypeError(f"[karar].{ad} sayısal olmalı")
            if not isfinite(deger) or deger < 0:
                raise ValueError(f"[karar].{ad} sonlu ve negatif olmayan olmalı")


def ayar_oku(yol: Path = CONFIG) -> KararAyari:
    """Eksik eşik için varsayılan uydurmadan yalnızca [karar] bölümünü okur."""
    with open(yol, "rb") as dosya:
        bolum = tomllib.load(dosya).get("karar", {})
    alanlar = KararAyari.__dataclass_fields__
    eksik = [f"[karar].{ad}" for ad in alanlar if ad not in bolum]
    if eksik:
        raise ValueError(f"Eksik karar ayarları: {', '.join(eksik)}")
    return KararAyari(**{ad: bolum[ad] for ad in alanlar})


class KararVerici:
    """Her oturum/video için ayrı oluşturulur; guncelle her karede çağrılır.

    İşaretin kendi zamanı kullanılır, yeniden iletmek ömrünü uzatmaz. Aynı
    addan yalnızca en yenisi saklanır. Vote o kareye aittir ve saklanmaz.
    Yüz kaybı desteği yalnızca gerçek işaretle yenilenir, kararla yenilenmez.
    """

    def __init__(self, ayar: KararAyari):
        self.ayar = ayar
        self._isaretler: dict[str, Isaret] = {}
        self._son_isaret: Isaret | None = None
        self._son_t: float | None = None
        self._durum = "uyanik"
        self._baslangic: float | None = None
        self._neden = ""
        self._aday: str | None = None
        self._aday_baslangic: float | None = None

    def guncelle(
        self, t_s: float, isaretler: Iterable[Isaret] = (), vote: Vote | None = None
    ) -> Decision:
        """Kesin artan kaynak saniyesi, Isaret listesi ve güncel belirsiz oyu.

        Pencere iki uçta dahildir: t-pencere <= işaret zamanı <= t.
        Uyanıktan çıkış X, uyanığa dönüş Y, diğer geçişler max(X,Y) bekler.
        Aday değişirse bekleme yeniden başlar. Örnekler arasında koşulun
        sürdüğü varsayılır; süreler kare sayısından değil t_s'den hesaplanır.
        """
        if not isfinite(t_s) or t_s < 0 or (self._son_t is not None and t_s <= self._son_t):
            raise ValueError("t_s sonlu, negatif olmayan ve kesin artan olmalı")
        gelen = list(isaretler)
        # Hatalı giriş nesnenin oturum durumunu değiştirmeden reddedilir.
        for isaret in gelen:
            if not isfinite(isaret.t_s) or not 0 <= isaret.t_s <= t_s:
                raise ValueError("İşaret zamanı sonlu ve 0 <= t_s <= kare zamanı olmalı")
            Isaret(isaret.ad, isaret.guc, isaret.t_s, isaret.neden)
        if vote is not None and (vote.durum != "belirsiz" or vote.t_s != t_s):
            raise ValueError("Vote belirsiz olmalı ve zamanı mevcut kareyle eşleşmeli")
        if self._baslangic is None:
            self._baslangic = t_s
        self._son_t = t_s

        for gelen_isaret in gelen:
            # Çağıranın sonradan değiştirdiği dataclass, geçmişi değiştirmesin.
            isaret = Isaret(**vars(gelen_isaret))
            eski = self._isaretler.get(isaret.ad)
            if eski is None or isaret.t_s >= eski.t_s:
                self._isaretler[isaret.ad] = isaret
            if self._son_isaret is None or isaret.t_s >= self._son_isaret.t_s:
                self._son_isaret = isaret
        self._isaretler = {
            ad: s for ad, s in self._isaretler.items() if t_s - s.t_s <= self.ayar.isaret_pencere_s
        }
        hedef, neden = self._hedef(t_s, vote)
        if hedef == self._durum:
            self._aday = self._aday_baslangic = None
            self._neden = neden
        else:
            if hedef != self._aday:
                self._aday, self._aday_baslangic = hedef, t_s
            bekleme = max(
                self.ayar.giris_s if hedef != "uyanik" else 0,
                self.ayar.cikis_s if self._durum != "uyanik" else 0,
            )
            if t_s - self._aday_baslangic >= bekleme:
                self._durum, self._baslangic, self._neden = hedef, t_s, neden
                self._aday = self._aday_baslangic = None
        return Decision(t_s, self._durum, self._baslangic, self._neden)

    def _hedef(self, t_s: float, vote: Vote | None) -> tuple[str, str]:
        etkin = sorted(self._isaretler.values(), key=lambda s: s.ad)
        neden = ";".join(dict.fromkeys(s.neden for s in etkin if s.neden))
        if (
            any(s.guc == "guclu" for s in etkin)
            or len({s.ad for s in etkin if s.guc == "zayif"}) >= 2
        ):
            return "yorgun", neden
        if (
            vote is not None
            and "yuz_yok" in vote.neden.split(";")
            and self._son_isaret is not None
            and t_s - self._son_isaret.t_s <= self.ayar.hemen_once_s
        ):
            return "yorgun", f"{self._son_isaret.neden};yuz_yok"
        if vote is not None:
            return "belirsiz", vote.neden
        if etkin:
            return "hafif_uykulu", neden
        return "uyanik", ""
