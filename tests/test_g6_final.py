"""G6 ön koşullar sağlanmadan final verisinin açılmaması."""

import pytest

from scripts import g6_final


def test_hazir_olmayan_g6_fold4u_acmaz_ve_etiket_olusturmaz(monkeypatch, tmp_path):
    monkeypatch.setattr(g6_final, "hazirlik", lambda: {"hazir": False, "sorunlar": ["PR bekliyor"]})

    def yasak(*a, **k):
        pytest.fail("Ön koşul sağlanmadan veri veya git yazımı yapıldı")

    monkeypatch.setattr(g6_final, "manifest", yasak)
    monkeypatch.setattr(g6_final.subprocess, "run", yasak)
    with pytest.raises(RuntimeError, match="ön koşulları"):
        g6_final.main(["--calistir", "--veri", str(tmp_path)])


def test_on_kontrol_gercek_olcumu_baslatmaz(monkeypatch):
    monkeypatch.setattr(g6_final, "hazirlik", lambda: {"hazir": True, "sorunlar": []})
    monkeypatch.setattr(g6_final, "manifest", lambda *a: pytest.fail("Veri açıldı"))
    assert g6_final.main([]) == 0


def test_donmus_ayar_ozeti_satir_sonundan_bagimsiz(tmp_path):
    a, b = tmp_path / "a.toml", tmp_path / "b.toml"
    a.write_bytes(b"[eye]\nperclos_esik=0.15\n")
    b.write_bytes(b"# yorum\r\n[eye]\r\nperclos_esik = 0.15\r\n")
    assert g6_final.config_ozeti(a) == g6_final.config_ozeti(b)
    b.write_text("[eye]\nperclos_esik=0.1\n", encoding="utf-8")
    assert g6_final.config_ozeti(a) != g6_final.config_ozeti(b)


def test_fold4_envanteri_eksikse_etiket_ve_test_baslamaz(monkeypatch, tmp_path):
    monkeypatch.setattr(g6_final, "hazirlik", lambda: {"hazir": True, "head": "ornek"})
    monkeypatch.setattr(g6_final, "KOK", tmp_path)
    monkeypatch.setattr(
        g6_final.subprocess, "run", lambda *a, **k: pytest.fail("Git yazımı yapıldı")
    )
    with pytest.raises(RuntimeError, match="envanteri"):
        g6_final.main(["--calistir", "--veri", str(tmp_path / "yok")])
    assert not (tmp_path / "data/reports/G6/final_test_kaydi.json").exists()


def test_v01_varsa_veri_okunmadan_tekrar_reddedilir(monkeypatch, tmp_path):
    monkeypatch.setattr(g6_final, "hazirlik", lambda: {"hazir": True, "head": "ornek"})
    monkeypatch.setattr(g6_final, "KOK", tmp_path)
    veri = tmp_path / "Fold4"
    veri.mkdir()
    for k in range(37, 49):
        for c in (0, 5, 10):
            (veri / f"F4_kisi{k:02d}_{c}.parquet").write_bytes(b"icerik_acilmayacak")
    (tmp_path / "labels").mkdir()
    (tmp_path / "labels/Fold4.csv").write_text("etiket", encoding="utf-8")
    (tmp_path / "config.toml").write_text(
        "[eye]\nperclos_esik=.15".replace("=.15", "=0.15"), encoding="utf-8"
    )
    monkeypatch.setattr(g6_final, "git", lambda *a: "v0.1")
    monkeypatch.setattr(g6_final, "manifest", lambda *a: pytest.fail("Veri okundu"))
    with pytest.raises(RuntimeError, match="v0.1 zaten"):
        g6_final.main(["--calistir", "--veri", str(veri)])
