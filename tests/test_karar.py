"""ClickUp G4 kabul senaryoları; gerçek video gerektirmez."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from contracts import Features, Isaret, Vote
from rules.goz_isaretleri import GozIsaretAyari, goz_isaretleri
from rules.karar import KararAyari, KararVerici, ayar_oku

ANLIK = KararAyari(isaret_pencere_s=1, hemen_once_s=3, giris_s=0, cikis_s=0)


def isaret(t, ad="perclos_yuksek"):
    guc = "guclu" if ad in ("uzun_kapanma", "bas_dusmesi") else "zayif"
    return Isaret(ad, guc, t, f"{ad}_ornek")


def test_tek_zayif_hafif_uykulu():
    karar = KararVerici(ANLIK).guncelle(0, [isaret(0)])
    assert karar.durum == "hafif_uykulu"
    assert karar.neden == "perclos_yuksek_ornek"
    assert karar.uyari is False


def test_iki_farkli_zayif_yorgun():
    karar = KararVerici(ANLIK).guncelle(0, [isaret(0), isaret(0, "sik_esneme")])
    assert karar.durum == "yorgun"
    assert set(karar.neden.split(";")) == {"perclos_yuksek_ornek", "sik_esneme_ornek"}


@pytest.mark.parametrize("ad", ["uzun_kapanma", "bas_dusmesi"])
def test_bir_guclu_yorgun(ad):
    assert KararVerici(ANLIK).guncelle(0, [isaret(0, ad)]).durum == "yorgun"


def test_bas_dusmesinden_sonra_yuz_kaybi_yorgun_kalir_ama_takilmaz():
    motor = KararVerici(ANLIK)
    assert motor.guncelle(0, [isaret(0, "bas_dusmesi")]).durum == "yorgun"
    # İşaret pencereden çıktı; yüz kaybı için ayrı yakın geçmiş hâlâ geçerli.
    karar = motor.guncelle(2, vote=Vote(2, "yuz_yok"))
    assert karar.durum == "yorgun" and "yuz_yok" in karar.neden
    assert motor.guncelle(3, vote=Vote(3, "yuz_yok")).durum == "yorgun"
    assert motor.guncelle(3.01, vote=Vote(3.01, "yuz_yok")).durum == "belirsiz"
    assert motor.guncelle(4).durum == "uyanik"


def test_hizla_gidip_gelen_isaretler_durumu_titretmez():
    motor = KararVerici(KararAyari(0, 0, 1, 2))
    for t, gelen in [(0, True), (0.2, False), (0.4, True), (0.6, False)]:
        assert motor.guncelle(t, [isaret(t)] if gelen else []).durum == "uyanik"
    assert motor.guncelle(1, [isaret(1)]).durum == "uyanik"
    assert motor.guncelle(2, [isaret(2)]).durum == "hafif_uykulu"
    for t, gelen in [(2.2, False), (2.4, True), (2.6, False), (2.8, True)]:
        assert motor.guncelle(t, [isaret(t)] if gelen else []).durum == "hafif_uykulu"


def test_kosul_bitince_cikis_suresi_sonunda_uyaniga_doner():
    motor = KararVerici(KararAyari(0, 0, 0.5, 2))
    assert motor.guncelle(0, [isaret(0)]).durum == "uyanik"
    assert motor.guncelle(0.5, [isaret(0.5)]).durum == "hafif_uykulu"
    assert motor.guncelle(1).durum == "hafif_uykulu"
    assert motor.guncelle(2.9).durum == "hafif_uykulu"
    karar = motor.guncelle(3)
    assert (karar.durum, karar.baslangic_s, karar.neden) == ("uyanik", 3, "")


def test_ayni_zayifin_tekrari_iki_farkli_isaret_sayilmaz():
    motor = KararVerici(ANLIK)
    assert motor.guncelle(0, [isaret(0), isaret(0)]).durum == "hafif_uykulu"
    assert motor.guncelle(0.5, [isaret(0.5)]).durum == "hafif_uykulu"


def test_farkli_karelerdeki_iki_zayif_pencerede_birlesir():
    motor = KararVerici(ANLIK)
    motor.guncelle(0, [isaret(0)])
    assert motor.guncelle(1, [isaret(1, "sik_esneme")]).durum == "yorgun"
    assert motor.guncelle(1.01).durum == "hafif_uykulu"


def test_eski_isareti_tekrar_gondermek_gecerliligini_uzatmaz():
    motor = KararVerici(ANLIK)
    eski = isaret(0, "uzun_kapanma")
    motor.guncelle(0, [eski])
    assert motor.guncelle(1, [eski]).durum == "yorgun"
    assert motor.guncelle(1.01, [eski]).durum == "uyanik"


@pytest.mark.parametrize("neden", ["yuz_yok", "karanlik", "bas_asiri_donuk"])
def test_yorgunluk_yokken_belirsiz_oncelikli(neden):
    assert KararVerici(ANLIK).guncelle(0, [isaret(0)], Vote(0, neden)).durum == (
        "yorgun" if neden == "yuz_yok" else "belirsiz"
    )
    assert KararVerici(ANLIK).guncelle(0, vote=Vote(0, neden)).durum == "belirsiz"


@pytest.mark.parametrize("neden", ["yuz_yok", "karanlik", "bas_asiri_donuk"])
def test_guclu_isaret_belirsiz_oyundan_oncelikli(neden):
    assert (
        KararVerici(ANLIK).guncelle(0, [isaret(0, "uzun_kapanma")], Vote(0, neden)).durum
        == "yorgun"
    )


def test_yakindaki_zayif_isaret_ardindan_yuz_kaybi_ve_birlesik_neden():
    motor = KararVerici(ANLIK)
    motor.guncelle(0, [isaret(0)])
    assert motor.guncelle(2, vote=Vote(2, "karanlik;yuz_yok")).durum == "yorgun"


def test_karanlik_yakindaki_isaret_icin_yuz_kaybi_istisnasi_degil():
    motor = KararVerici(ANLIK)
    motor.guncelle(0, [isaret(0, "bas_dusmesi")])
    assert motor.guncelle(2, vote=Vote(2, "karanlik")).durum == "belirsiz"


def test_vote_gecmiste_saklanmaz():
    motor = KararVerici(ANLIK)
    assert motor.guncelle(0, vote=Vote(0, "yuz_yok")).durum == "belirsiz"
    assert motor.guncelle(1).durum == "uyanik"


def test_durum_baslangici_geciste_degiser_her_karede_yenilenmez():
    motor = KararVerici(KararAyari(0, 0, 1, 2))
    assert motor.guncelle(10).baslangic_s == 10
    assert motor.guncelle(11, [isaret(11)]).baslangic_s == 10
    assert motor.guncelle(12, [isaret(12)]).baslangic_s == 12
    assert motor.guncelle(13, [isaret(13)]).baslangic_s == 12


def test_iki_uyanik_olmayan_durum_arasinda_giris_ve_cikis_beklenir():
    motor = KararVerici(KararAyari(0, 0, 1, 2))
    motor.guncelle(0, [isaret(0)])
    motor.guncelle(1, [isaret(1)])
    assert motor.guncelle(2, [isaret(2, "bas_dusmesi")]).durum == "hafif_uykulu"
    assert motor.guncelle(3, [isaret(3, "bas_dusmesi")]).durum == "hafif_uykulu"
    assert motor.guncelle(4, [isaret(4, "bas_dusmesi")]).durum == "yorgun"


def test_aday_degismesi_bekleme_suresini_sifirlar():
    motor = KararVerici(KararAyari(0, 0, 1, 1))
    motor.guncelle(0, [isaret(0)])
    motor.guncelle(0.5, [isaret(0.5, "bas_dusmesi")])
    assert motor.guncelle(1, [isaret(1, "bas_dusmesi")]).durum == "uyanik"
    assert motor.guncelle(1.5, [isaret(1, "bas_dusmesi")]).durum == "uyanik"
    assert motor.guncelle(2, [isaret(2, "bas_dusmesi")]).durum == "uyanik"
    assert motor.guncelle(2.5, [isaret(2.5, "bas_dusmesi")]).durum == "uyanik"
    assert motor.guncelle(3, [isaret(3, "bas_dusmesi")]).durum == "yorgun"


def test_sahte_goz_olcumu_g3_ve_g4e_baglanir():
    motor = KararVerici(ANLIK)
    olcum = Features(t_s=2, yuz_var=True, kapali_sure_s=1.6, perclos=0, parlaklik=120)
    gelen = goz_isaretleri(olcum, GozIsaretAyari(1.5, 0.15, 40))
    karar = motor.guncelle(2, gelen)
    assert (karar.durum, karar.neden) == ("yorgun", "goz_kapali_1.6s")


@pytest.mark.parametrize(
    "ad", ["normal_operator", "kitap_okuma", "karanlik", "bas_dusmesi_yuz_kaybi"]
)
def test_sozlesmedeki_sahte_diziler(ad):
    p = Path(__file__).parent / "fixtures" / f"{ad}.json"
    motor = KararVerici(ANLIK)
    for r in json.loads(p.read_text(encoding="utf-8"))["kayitlar"]:
        karar = motor.guncelle(
            r["frame"]["t_s"],
            [Isaret(**s) for s in r["isaretler"]],
            Vote(**r["vote"]) if r["vote"] else None,
        )
        assert karar.durum == r["decision"]["durum"]


def test_oturumlar_birbirinden_bagimsiz():
    a, b = KararVerici(ANLIK), KararVerici(ANLIK)
    a.guncelle(10, [isaret(10, "bas_dusmesi")])
    assert b.guncelle(0).durum == "uyanik"


def test_isaret_nesnesinin_sonradan_degismesi_gecmisi_degistirmez():
    motor = KararVerici(ANLIK)
    s = isaret(0, "bas_dusmesi")
    motor.guncelle(0, [s])
    s.t_s = 100
    assert motor.guncelle(2).durum == "uyanik"


@pytest.mark.parametrize("t", [-1, float("nan"), float("inf")])
def test_gecersiz_kare_zamani_reddedilir(t):
    with pytest.raises(ValueError, match="t_s"):
        KararVerici(ANLIK).guncelle(t)


@pytest.mark.parametrize("t", [1, 0.5])
def test_esit_veya_geriye_giden_zaman_reddedilir(t):
    motor = KararVerici(ANLIK)
    motor.guncelle(1)
    with pytest.raises(ValueError, match="artan"):
        motor.guncelle(t)


@pytest.mark.parametrize("t", [-1, 2, float("nan"), float("inf")])
def test_gecersiz_isaret_zamani_durumu_degistirmeden_reddedilir(t):
    motor = KararVerici(ANLIK)
    with pytest.raises(ValueError, match="İşaret zamanı"):
        motor.guncelle(1, [isaret(t)])
    assert motor.guncelle(1).durum == "uyanik"


def test_eski_vote_reddedilir():
    with pytest.raises(ValueError, match="Vote"):
        KararVerici(ANLIK).guncelle(1, vote=Vote(0, "yuz_yok"))


def test_ayarlar_dosyadan_okunur(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text(
        "[karar]\nisaret_pencere_s=7\nhemen_once_s=4\ngiris_s=1\ncikis_s=3\n", encoding="utf-8"
    )
    assert ayar_oku(p) == KararAyari(7, 4, 1, 3)
    assert ayar_oku().giris_s > 0


def test_eksik_ayar_anlasilir_hata_verir(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text("[karar]\ngiris_s=1\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\[karar\].isaret_pencere_s"):
        ayar_oku(p)


@pytest.mark.parametrize("alan", vars(ANLIK))
@pytest.mark.parametrize("deger", [-1, float("nan"), float("inf"), True, "1"])
def test_gecersiz_ayar_reddedilir(alan, deger):
    with pytest.raises((ValueError, TypeError), match=alan):
        replace(ANLIK, **{alan: deger})


def test_histerezis_ile_tam_durum_sirasi():
    motor = KararVerici(KararAyari(0, 3, 0.5, 1))
    akis = [
        (0, [], "uyanik"),
        (1, [isaret(1)], "uyanik"),
        (1.5, [isaret(1.5)], "hafif_uykulu"),
        (2, [isaret(2, "bas_dusmesi")], "hafif_uykulu"),
        (3, [isaret(3, "bas_dusmesi")], "yorgun"),
        (4, [], "yorgun"),
        (4.9, [], "yorgun"),
        (5, [], "uyanik"),
    ]
    for t, gelen, beklenen in akis:
        assert motor.guncelle(t, gelen).durum == beklenen


def test_yuz_kaybi_histerezisle_yorgunlugu_korur_ve_suresi_dolar():
    motor = KararVerici(KararAyari(0, 3, 0.5, 1))
    motor.guncelle(0, [isaret(0, "bas_dusmesi")])
    assert motor.guncelle(0.5, [isaret(0.5, "bas_dusmesi")]).durum == "yorgun"
    assert motor.guncelle(1, vote=Vote(1, "yuz_yok")).durum == "yorgun"
    assert motor.guncelle(3.5, vote=Vote(3.5, "yuz_yok")).durum == "yorgun"
    assert motor.guncelle(3.75, vote=Vote(3.75, "yuz_yok")).durum == "yorgun"
    assert motor.guncelle(4.75, vote=Vote(4.75, "yuz_yok")).durum == "belirsiz"
    assert motor.guncelle(5).durum == "belirsiz"
    assert motor.guncelle(6).durum == "uyanik"
