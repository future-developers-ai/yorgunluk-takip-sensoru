"""Canlı operatör yorgunluk takip sistemi ve başlangıç kalibrasyonu (ClickUp G4).

Akış:
    görüntü (KareKaynagi) → MediaPipe (YuzAnalizci) → ölçümler (görünürlük,
    ağız, baş, göz) → işaretler ve `belirsiz` oyu → karar → uyarı ve JSON.

Kullanım:
    python -m app.main --source 0
    python -m app.main --source video.mp4 --cikti data/panel.jsonl --ekransiz

Henüz `main` dalında olmayan modüller (ör. göz veya karar modülü) varsa
sözleşmeye uygun yedek (sahte) sürümle çalışır; modüller eklendiğinde
otomatik olarak gerçek sürümleri kullanır.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import TextIO

import cv2

from app.alert import ses_cal
from app.output import PanelCiktisi
from capture.source import KareKaynagi
from capture.tracker import YuzAnalizci
from contracts import Decision, FaceObs, Features, Frame, Isaret, Vote
from features.mouth import AgizOlcer
from features.visibility import GorunurlukOlcer
from rules.belirsiz import BelirsizAyari, ayar_oku as belirsiz_ayari_oku, belirsiz_oyu
from rules.esneme_isareti import esneme_isareti
from yorgunluk.config import AgizAyari, UyariAyari, agiz_ayari_oku, uyari_ayari_oku

try:
    from features.head import BasOlcer
except ImportError:  # pragma: no cover  PR #16 birleşmeden önce yedek
    BasOlcer = None

try:
    from rules.bas_dusmesi import bas_dusmesi_isareti
except ImportError:  # pragma: no cover  G3 PR birleşmeden önce yedek
    bas_dusmesi_isareti = None


def _yedek_karar(
    t_s: float,
    isaretler: list[Isaret],
    oy: Vote | None,
    onceki_durum: str,
    baslangic_s: float,
) -> Decision:
    """Karar modülü henüz mevcut değilken sözleşmeye uygun öncelik sırasıyla karar verir."""
    gucluler = [i for i in isaretler if i.guc == "guclu"]
    zayiflar = {i.ad: i for i in isaretler if i.guc == "zayif"}

    if gucluler or len(zayiflar) >= 2:
        durum = "yorgun"
        neden = ";".join(i.neden for i in isaretler)
    elif oy is not None:
        durum = "belirsiz"
        neden = oy.neden
    elif len(zayiflar) == 1:
        durum = "hafif_uykulu"
        neden = next(iter(zayiflar.values())).neden
    else:
        durum = "uyanik"
        neden = ""

    yeni_baslangic = t_s if durum != onceki_durum else baslangic_s
    return Decision(t_s=t_s, durum=durum, baslangic_s=yeni_baslangic, neden=neden)


@dataclass(frozen=True)
class KareSonucu:
    """Tek karenin işlenmesi sonunda üretilen özet çıktı."""

    t_s: float
    kalibre_mi: bool
    kalan_kalibrasyon_s: float
    karar: Decision
    panel_kaydi: dict | None


class CanliSistem:
    """Tüm ölçüm, kural, karar ve JSON çıktı akışını yöneten ana sınıf."""

    def __init__(
        self,
        kalibrasyon_s: float = 30.0,
        *,
        akis: TextIO | None = None,
        ses_etkin: bool = False,
        agiz_ayari: AgizAyari | None = None,
        uyari_ayari: UyariAyari | None = None,
        belirsiz_ayari: BelirsizAyari | None = None,
    ) -> None:
        self.kalibrasyon_s = max(0.0, float(kalibrasyon_s))
        self.ses_etkin = ses_etkin
        self._agiz_ayari = agiz_ayari if agiz_ayari is not None else agiz_ayari_oku()
        self._uyari_ayari = uyari_ayari if uyari_ayari is not None else uyari_ayari_oku()
        self._belirsiz_ayari = (
            belirsiz_ayari if belirsiz_ayari is not None else belirsiz_ayari_oku()
        )

        self._gorunurluk = GorunurlukOlcer()
        self._agiz = AgizOlcer(self._agiz_ayari)
        self._bas = (
            BasOlcer(kalibrasyon_s=self.kalibrasyon_s, yumusatma_alfa=0.35)
            if BasOlcer is not None
            else None
        )
        self._panel = PanelCiktisi(self._uyari_ayari, akis=akis)

        self._baslangic_t: float | None = None
        self._onceki_durum = "uyanik"
        self._durum_baslangic_s = 0.0

    def obs_isle(self, obs: FaceObs) -> KareSonucu:
        """Tek bir `FaceObs` gözlemini tüm boru hattından geçirir."""
        t_s = float(obs.t_s)
        if self._baslangic_t is None:
            self._baslangic_t = t_s
        gecen = t_s - self._baslangic_t
        kalan = max(0.0, self.kalibrasyon_s - gecen)
        kalibre_mi = kalan <= 0.0

        parlaklik = float(obs.parlaklik) if obs.parlaklik is not None else 0.0
        gor = self._gorunurluk.guncelle(t_s, obs.yuz_var, parlaklik)

        agiz_oz = self._agiz.obs_guncelle(obs)
        bas_olcum = self._bas.obs_guncelle(obs) if self._bas is not None else None
        yaw_deg = bas_olcum.yaw_deg if bas_olcum is not None else None
        pitch_deg = bas_olcum.pitch_deg if bas_olcum is not None else None
        pitch_hizi = bas_olcum.pitch_hizi_deg_s if bas_olcum is not None else None

        goz_skor: float | None = None
        if obs.yuz_var and obs.eye_blink_left is not None and obs.eye_blink_right is not None:
            goz_skor = 0.5 * (obs.eye_blink_left + obs.eye_blink_right)

        ozellikler = Features(
            t_s=t_s,
            yuz_var=obs.yuz_var,
            goz_kapali_skor=goz_skor,
            jaw_open=agiz_oz.jaw_open if agiz_oz is not None else None,
            esneme_sayisi=agiz_oz.esneme_sayisi if agiz_oz is not None else None,
            pitch_deg=pitch_deg,
            yaw_deg=yaw_deg,
            parlaklik=parlaklik,
        )

        oy = belirsiz_oyu(gor, yaw_deg, self._belirsiz_ayari)
        isaretler: list[Isaret] = []
        if kalibre_mi and oy is None:
            esneme = esneme_isareti(ozellikler, self._agiz_ayari)
            if esneme is not None:
                isaretler.append(esneme)
            if bas_dusmesi_isareti is not None:
                bas_is = bas_dusmesi_isareti(
                    t_s=t_s,
                    yuz_var=obs.yuz_var,
                    pitch_deg=pitch_deg,
                    pitch_hizi_deg_s=pitch_hizi,
                    goz_kapali_skor=goz_skor,
                    parlaklik=parlaklik,
                )
                if bas_is is not None:
                    isaretler.append(bas_is)

        karar = _yedek_karar(
            t_s=t_s,
            isaretler=isaretler,
            oy=oy,
            onceki_durum=self._onceki_durum,
            baslangic_s=self._durum_baslangic_s,
        )
        self._onceki_durum = karar.durum
        self._durum_baslangic_s = karar.baslangic_s

        kayit = self._panel.isle(karar)
        if kayit is not None and kayit["uyari"] and karar.durum == "yorgun" and self.ses_etkin:
            ses_cal()

        return KareSonucu(
            t_s=t_s,
            kalibre_mi=kalibre_mi,
            kalan_kalibrasyon_s=kalan,
            karar=karar,
            panel_kaydi=kayit,
        )


def _ekran_ciz(kare: Frame, sonuc: KareSonucu) -> None:
    if kare.goruntu is None:
        return
    goruntu = kare.goruntu
    cv2.rectangle(goruntu, (0, 0), (goruntu.shape[1], 64), (0, 0, 0), -1)
    if not sonuc.kalibre_mi:
        metin = f"30 saniye kameraya bakin... Kalan: {sonuc.kalan_kalibrasyon_s:.1f}s"
        renk = (0, 220, 255)
    else:
        neden = f" ({sonuc.karar.neden})" if sonuc.karar.neden else ""
        metin = f"Durum: {sonuc.karar.durum.upper()}{neden}"
        renk = {
            "uyanik": (0, 230, 0),
            "hafif_uykulu": (0, 200, 255),
            "yorgun": (0, 0, 255),
            "belirsiz": (180, 180, 180),
        }.get(sonuc.karar.durum, (255, 255, 255))
    cv2.putText(goruntu, metin, (12, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.75, renk, 2)


def calistir(
    source: int | str | Path = 0,
    cikti_jsonl: Path = Path("data/panel_cikti.jsonl"),
    kalibrasyon_s: float = 30.0,
    ekransiz: bool = False,
    maks_kare: int | None = None,
) -> int:
    """Kaynaktan kareleri okuyup canlı yorgunluk takip döngüsünü çalıştırır."""
    cikti_jsonl = Path(cikti_jsonl)
    cikti_jsonl.parent.mkdir(parents=True, exist_ok=True)
    islenen = 0
    with (
        open(cikti_jsonl, "w", encoding="utf-8") as dosya,
        KareKaynagi(source, maks_kare=maks_kare) as kaynak,
        YuzAnalizci() as analizci,
    ):
        sistem = CanliSistem(
            kalibrasyon_s=kalibrasyon_s,
            akis=dosya,
            ses_etkin=not ekransiz,
        )
        onceki_ms = -1
        for kare in kaynak:
            ms = max(round(kare.t_s * 1000), onceki_ms + 1)
            onceki_ms = ms
            assert kare.goruntu is not None
            obs = analizci.analiz_et(kare.goruntu, ms)
            sonuc = sistem.obs_isle(obs)
            islenen += 1
            if not ekransiz:
                _ekran_ciz(kare, sonuc)
                cv2.imshow("Operator Yorgunluk Takip (q: cikis)", kare.goruntu)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    if not ekransiz:
        cv2.destroyAllWindows()
    return islenen


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Canlı operatör yorgunluk takip sistemi")
    parser.add_argument("--source", default="0", help="Webcam indeksi (0) veya video yolu")
    parser.add_argument("--cikti", type=Path, default=Path("data/panel_cikti.jsonl"))
    parser.add_argument("--kalibrasyon-s", type=float, default=30.0)
    parser.add_argument("--ekransiz", action="store_true", help="Pencere açmadan çalıştır")
    parser.add_argument("--maks-kare", type=int, default=None, help="En fazla işlenecek kare")
    args = parser.parse_args(argv)
    calistir(
        source=args.source,
        cikti_jsonl=args.cikti,
        kalibrasyon_s=args.kalibrasyon_s,
        ekransiz=args.ekransiz,
        maks_kare=args.maks_kare,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
