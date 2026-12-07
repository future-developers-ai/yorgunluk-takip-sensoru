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
from dataclasses import dataclass, replace
from pathlib import Path
import sys
from typing import TextIO

import cv2

from app.output import PanelCiktisi
from app.overlay import CizimBilgisi, isaretle
from app.ses import BasEgimiKurali, NabizSesi, ses_ayari_oku
from capture.source import KareKaynagi
from capture.tracker import YuzAnalizci
from contracts import Decision, FaceObs, Features, Frame, Isaret
from features.eye import GozOlcer, ayar_oku as goz_ayari_oku
from features.head import BasOlcer
from features.mouth import AgizOlcer
from features.visibility import GorunurlukOlcer
from rules.bas_dusmesi import bas_dusmesi_isareti
from rules.belirsiz import BelirsizAyari, ayar_oku as belirsiz_ayari_oku, belirsiz_oyu
from rules.esneme_isareti import esneme_isareti
from rules.goz_isaretleri import (
    GozIsaretAyari,
    ayar_oku as goz_isaret_ayari_oku,
    goz_isaretleri,
)
from rules.karar import KararAyari, KararVerici, ayar_oku as karar_ayari_oku
from yorgunluk.config import AgizAyari, UyariAyari, agiz_ayari_oku, uyari_ayari_oku


@dataclass(frozen=True)
class KareSonucu:
    """Tek karenin işlenmesi sonunda üretilen özet çıktı."""

    t_s: float
    kalibre_mi: bool
    kalan_kalibrasyon_s: float
    karar: Decision
    panel_kaydi: dict | None
    cizim: CizimBilgisi | None = None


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
        goz_isaret_ayari: GozIsaretAyari | None = None,
        karar_ayari: KararAyari | None = None,
    ) -> None:
        self.kalibrasyon_s = max(0.0, float(kalibrasyon_s))
        self.ses_etkin = ses_etkin
        self._agiz_ayari = agiz_ayari if agiz_ayari is not None else agiz_ayari_oku()
        self._uyari_ayari = uyari_ayari if uyari_ayari is not None else uyari_ayari_oku()
        self._belirsiz_ayari = (
            belirsiz_ayari if belirsiz_ayari is not None else belirsiz_ayari_oku()
        )
        self._goz_isaret_ayari = (
            goz_isaret_ayari if goz_isaret_ayari is not None else goz_isaret_ayari_oku()
        )
        self._karar_verici = KararVerici(
            karar_ayari if karar_ayari is not None else karar_ayari_oku()
        )

        self._gorunurluk = GorunurlukOlcer()
        self._agiz = AgizOlcer(self._agiz_ayari)
        self._bas = BasOlcer(kalibrasyon_s=self.kalibrasyon_s, yumusatma_alfa=0.35)
        self._panel = PanelCiktisi(self._uyari_ayari, akis=akis)

        try:
            self._goz: GozOlcer | None = GozOlcer(
                replace(goz_ayari_oku(), kalibrasyon_canli_s=self.kalibrasyon_s)
            )
        except (OSError, ValueError):
            self._goz = None
        self._son_uyari_t: float | None = None

        # Nabız sesi: göz >= 1,5 sn kapalı, baş düşmesi ya da baş eğimiyle 5 sn çalar;
        # esneme yalnızca `hafif_uykulu` ekran bildirimi üretir, ses çalmaz.
        self._ses_ayari = ses_ayari_oku()
        self._bas_egimi = BasEgimiKurali(self._ses_ayari)
        self._nabiz = NabizSesi(self._ses_ayari) if ses_etkin else None
        self._son_ses_t: float | None = None
        self._onceki_goz_alarm = False
        self._goz_alarm_esik_s = 1.5

        self._baslangic_t: float | None = None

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

        goz_olcum = self._goz_olc(obs)
        oy = belirsiz_oyu(gor, yaw_deg, self._belirsiz_ayari)
        isaretler: list[Isaret] = []
        if kalibre_mi and oy is None:
            isaretler.extend(goz_isaretleri(goz_olcum, self._goz_isaret_ayari))
            esneme = esneme_isareti(ozellikler, self._agiz_ayari)
            if esneme is not None:
                isaretler.append(esneme)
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

        karar = self._karar_verici.guncelle(t_s, isaretler=isaretler, vote=oy)

        kayit = self._panel.isle(karar)
        if kayit is not None and kayit["uyari"]:
            self._son_uyari_t = t_s

        roll_deg = bas_olcum.roll_deg if bas_olcum is not None else None
        bas_kalibre = bas_olcum is not None and bas_olcum.kalibre_mi
        egim = self._bas_egimi.guncelle(
            t_s,
            pitch_deg if bas_kalibre else None,
            roll_deg if bas_kalibre else None,
        )
        goz_kapali_sure = (
            goz_olcum.kapali_sure_s
            if goz_olcum is not None and goz_olcum.kapali_sure_s is not None
            else 0.0
        )
        goz_alarm = kalibre_mi and oy is None and goz_kapali_sure >= self._goz_alarm_esik_s
        goz_yeni_tetik = goz_alarm and not self._onceki_goz_alarm
        self._onceki_goz_alarm = goz_alarm

        bas_dusmesi_var = any(i.ad == "bas_dusmesi" for i in isaretler)
        # Esneme (sik_esneme) sesli alarm tetiklemez; yalnızca hafif_uykulu bildirimi verir.
        if goz_yeni_tetik or bas_dusmesi_var or egim:
            self._son_ses_t = t_s
            if self._nabiz is not None:
                self._nabiz.tetikle()
        ses_aktif = (
            self._son_ses_t is not None and (t_s - self._son_ses_t) < self._ses_ayari.tutma_s
        )

        cizim = CizimBilgisi(
            t_s=t_s,
            durum=karar.durum,
            neden=karar.neden,
            kalan_kalibrasyon_s=kalan,
            goz_skor=goz_skor,
            goz_esik=self._goz.kapali_esik if self._goz is not None else None,
            perclos=goz_olcum.perclos if goz_olcum is not None else None,
            kapali_sure_s=goz_olcum.kapali_sure_s if goz_olcum is not None else None,
            jaw_open=obs.jaw_open,
            jaw_esik=self._agiz_ayari.jaw_esik,
            esneme_sayisi=agiz_oz.esneme_sayisi if agiz_oz is not None else None,
            parlaklik=parlaklik,
            yaw_deg=yaw_deg,
            pitch_deg=pitch_deg,
            roll_deg=roll_deg,
            pitch_hizi_deg_s=pitch_hizi,
            bas_kalibre_mi=bas_kalibre,
            son_uyari_t_s=self._son_uyari_t,
            ses_aktif=ses_aktif,
        )

        return KareSonucu(
            t_s=t_s,
            kalibre_mi=kalibre_mi,
            kalan_kalibrasyon_s=kalan,
            karar=karar,
            panel_kaydi=kayit,
            cizim=cizim,
        )

    def kapat(self) -> None:
        """Arka plandaki nabız sesini durdurur."""
        if self._nabiz is not None:
            self._nabiz.kapat()

    def _goz_olc(self, obs: FaceObs) -> Features | None:
        """Göz ölçümünü günceller; ekran için olduğundan hata oturumu düşürmez."""
        if self._goz is None:
            return None
        try:
            return self._goz.obs_guncelle(obs)
        except ValueError:
            # Örn. kalibrasyonda gözler kapalıydı. Karar hattı etkilenmez.
            self._goz = None
            return None


def _ekran_ciz(kare: Frame, sonuc: KareSonucu, obs: FaceObs) -> None:
    """Yüz çizgilerini ve bilgi bandını kareye çizer (kurallar: app/overlay.py)."""
    if kare.goruntu is None or sonuc.cizim is None:
        return
    isaretle(kare.goruntu, obs, sonuc.cizim)


def calistir(
    source: int | str | Path = 0,
    cikti_jsonl: Path = Path("data/panel_cikti.jsonl"),
    kalibrasyon_s: float = 30.0,
    ekransiz: bool = False,
    maks_kare: int | None = None,
    hedef_fps: float | None = None,
) -> int:
    """Kaynaktan kareleri okuyup canlı yorgunluk takip döngüsünü çalıştırır."""
    if hedef_fps is not None and hedef_fps <= 0:
        raise ValueError(f"hedef_fps pozitif olmalı: {hedef_fps}")
    min_aralik = (1.0 / hedef_fps) if hedef_fps is not None else 0.0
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
        son_islenen_t: float | None = None
        try:
            for kare in kaynak:
                if (
                    min_aralik > 0.0
                    and son_islenen_t is not None
                    and (kare.t_s - son_islenen_t) < min_aralik - 1e-9
                ):
                    continue
                son_islenen_t = kare.t_s
                ms = max(round(kare.t_s * 1000), onceki_ms + 1)
                onceki_ms = ms
                assert kare.goruntu is not None
                obs = analizci.analiz_et(kare.goruntu, ms)
                sonuc = sistem.obs_isle(obs)
                islenen += 1
                if not ekransiz:
                    _ekran_ciz(kare, sonuc, obs)
                    cv2.imshow("Operator Yorgunluk Takip (q: cikis)", kare.goruntu)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
        finally:
            sistem.kapat()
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
    parser.add_argument(
        "--hedef-fps",
        type=float,
        default=None,
        help="İsteğe bağlı azami işlem hızı (örn. 12 veya 15 kare/sn); boşsa tam hız",
    )
    args = parser.parse_args(argv)
    calistir(
        source=args.source,
        cikti_jsonl=args.cikti,
        kalibrasyon_s=args.kalibrasyon_s,
        ekransiz=args.ekransiz,
        maks_kare=args.maks_kare,
        hedef_fps=args.hedef_fps,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
