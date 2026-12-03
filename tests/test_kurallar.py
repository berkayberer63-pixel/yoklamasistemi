"""Yoklama iş kuralları, çift kayıt engeli, çoklu yüz ve mahremiyet birim testleri (BM 327)."""

from __future__ import annotations

import sqlite3

import pytest

from src.config import YoklamaKuralAyarlari
from src.recognizer import FakeRecognizer, TanimaSonucu
from src.rules import (
    YoklamaServisi,
    gecikme_ve_durum_hesapla,
    gonullu_kaydet,
    oturum_ac,
    oturumu_kapat,
    yoklama_duzelt,
    yoklama_kaydet,
)


def test_erken_gelen_kisi_geldi_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 08:55:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 0.0
    assert durum == "geldi"


def test_tam_baslangic_ani_geldi_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:00:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 0.0
    assert durum == "geldi"


def test_tolerans_siniri_tam_10_dakika_geldi_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:10:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 10.0
    assert durum == "geldi"


def test_tolerans_siniri_bir_saniye_oncesi_geldi_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:09:59",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme < 10.0
    assert durum == "geldi"


def test_tolerans_ust_sinir_10_dk_1_sn_gec_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:10:01",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme > 10.0
    assert durum == "gec"


def test_12_dakika_sonra_gelen_gec_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:12:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 12.0
    assert durum == "gec"


def test_devamsizlik_siniri_tam_20_dakika_gec_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:20:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 20.0
    assert durum == "gec"


def test_devamsizlik_siniri_ustunde_21_dakika_gelmedi_sayilir(ayarlar):
    gecikme, durum = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00",
        "2026-12-03 09:21:00",
        ayarlar.yoklama_kurallari,
    )
    assert gecikme == 21.0
    assert durum == "gelmedi"


def test_yapilandirma_degisince_gec_kalma_kurali_degisir():
    ozel_kurallar = YoklamaKuralAyarlari(
        tolerans_dakika=5,
        devamsizlik_siniri_dakika=15,
    )
    _, durum_8dk = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00", "2026-12-03 09:08:00", ozel_kurallar
    )
    _, durum_16dk = gecikme_ve_durum_hesapla(
        "2026-12-03 09:00:00", "2026-12-03 09:16:00", ozel_kurallar
    )
    assert durum_8dk == "gec"
    assert durum_16dk == "gelmedi"


def test_ayni_kisi_uc_kez_bakarsa_tek_kayit_yazilir(db_conn, ayarlar):
    kisi_id = gonullu_kaydet(db_conn, "2026001", "Ali Veli", True, [0.1, 0.2, 0.3])
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    servis = YoklamaServisi(db_conn, ayarlar, FakeRecognizer())

    s1 = servis.kareden_yoklama_al(oturum_id, [[0.1, 0.2, 0.3]], "2026-12-03 09:02:00")
    s2 = servis.kareden_yoklama_al(oturum_id, [[0.1, 0.2, 0.3]], "2026-12-03 09:03:00")
    s3 = servis.kareden_yoklama_al(oturum_id, [[0.1, 0.2, 0.3]], "2026-12-03 09:15:00")

    assert s1.sonuclar[0].islem == "kaydedildi"
    assert s2.sonuclar[0].islem == "zaten_alindi"
    assert s3.sonuclar[0].islem == "zaten_alindi"

    adet = db_conn.execute(
        "SELECT COUNT(*) FROM yoklama_kayitlari WHERE ders_oturumu_id = ? AND kisi_id = ?",
        (oturum_id, kisi_id),
    ).fetchone()[0]
    assert adet == 1


def test_veritabani_unique_kisiti_dogrudan_engeller(db_conn):
    kisi_id = gonullu_kaydet(db_conn, "2026002", "Ayse Yilmaz", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")

    db_conn.execute(
        """
        INSERT INTO yoklama_kayitlari (ders_oturumu_id, kisi_id, yoklama_zamani, durum)
        VALUES (?, ?, '2026-12-03 09:01:00', 'geldi')
        """,
        (oturum_id, kisi_id),
    )
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            """
            INSERT INTO yoklama_kayitlari (ders_oturumu_id, kisi_id, yoklama_zamani, durum)
            VALUES (?, ?, '2026-12-03 09:02:00', 'geldi')
            """,
            (oturum_id, kisi_id),
        )


def test_ayni_kisi_farkli_oturumlarda_kaydedilebilir(db_conn, ayarlar):
    kisi_id = gonullu_kaydet(db_conn, "2026003", "Mehmet Kaya", True)
    oturum1 = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    oturum2 = oturum_ac(db_conn, "BM222", "Hafta 2", "2026-12-10 09:00:00")

    r1 = yoklama_kaydet(
        db_conn, oturum1, kisi_id, "2026-12-03 09:05:00", ayarlar.yoklama_kurallari
    )
    r2 = yoklama_kaydet(
        db_conn, oturum2, kisi_id, "2026-12-10 09:12:00", ayarlar.yoklama_kurallari
    )
    assert r1.islem == "kaydedildi" and r1.durum == "geldi"
    assert r2.islem == "kaydedildi" and r2.durum == "gec"


def test_ayni_karede_iki_farkli_kisi_ikisi_de_kaydedilir(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026004", "Deniz Ak", True, [0.0, 0.0, 0.0])
    k2 = gonullu_kaydet(db_conn, "2026005", "Ece Demir", True, [1.0, 1.0, 1.0])
    oturum_id = oturum_ac(db_conn, "BM327", "Hafta 1", "2026-12-03 10:00:00")

    servis = YoklamaServisi(db_conn, ayarlar, FakeRecognizer())
    kare_sonuc = servis.kareden_yoklama_al(
        oturum_id,
        [[0.02, 0.01, 0.0], [0.98, 1.01, 1.0]],
        "2026-12-03 10:04:00",
    )
    assert kare_sonuc.algilanan_yuz_sayisi == 2
    assert [s.kisi_id for s in kare_sonuc.sonuclar] == [k1, k2]
    assert all(s.islem == "kaydedildi" for s in kare_sonuc.sonuclar)


def test_ayni_karede_taninan_ve_taninmayan_yuz_birlikte_islenir(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026006", "Can Ozturk", True, [0.2, 0.2, 0.2])
    oturum_id = oturum_ac(db_conn, "BM327", "Hafta 1", "2026-12-03 10:00:00")

    servis = YoklamaServisi(db_conn, ayarlar, FakeRecognizer())
    kare_sonuc = servis.kareden_yoklama_al(
        oturum_id,
        [[0.21, 0.2, 0.2], [5.0, 5.0, 5.0]],
        "2026-12-03 10:03:00",
    )
    assert kare_sonuc.algilanan_yuz_sayisi == 2
    assert kare_sonuc.sonuclar[0].islem == "kaydedildi"
    assert kare_sonuc.sonuclar[0].kisi_id == k1
    assert kare_sonuc.sonuclar[1].islem == "taninmadi"


def test_esik_mesafesi_ustundeki_eslesme_reddedilir(db_conn, ayarlar):
    gonullu_kaydet(db_conn, "2026007", "Zeynep Can", True, [0.1, 0.1, 0.1])
    oturum_id = oturum_ac(db_conn, "BM327", "Hafta 1", "2026-12-03 10:00:00")

    sahte = FakeRecognizer(
        sabit_sonuclar=[
            TanimaSonucu(
                kisi_id=1,
                ad_soyad="Zeynep Can",
                mesafe=0.72,  # esik 0.55 ustunde
                tanindi=True,
            )
        ]
    )
    servis = YoklamaServisi(db_conn, ayarlar, sahte)
    kare_sonuc = servis.kareden_yoklama_al(oturum_id, "sahte_kare", "2026-12-03 10:03:00")
    assert kare_sonuc.sonuclar[0].islem == "taninmadi"


def test_kapali_oturuma_yoklama_alinamaz(db_conn, ayarlar):
    kisi_id = gonullu_kaydet(db_conn, "2026008", "Berkay Tas", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    oturumu_kapat(db_conn, oturum_id, "2026-12-03 10:30:00")

    with pytest.raises(ValueError, match="Kapalı oturuma yoklama alınamaz"):
        yoklama_kaydet(
            db_conn, oturum_id, kisi_id, "2026-12-03 10:35:00", ayarlar.yoklama_kurallari
        )


def test_oturum_kapatilinca_gelmeyenler_isaretlenir(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026009", "Gelen Kisi", True)
    k2 = gonullu_kaydet(db_conn, "2026010", "Gelmeyen Kisi", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")

    yoklama_kaydet(
        db_conn, oturum_id, k1, "2026-12-03 09:04:00", ayarlar.yoklama_kurallari
    )
    eklenen_gelmedi = oturumu_kapat(db_conn, oturum_id, "2026-12-03 10:30:00")
    assert eklenen_gelmedi == 1

    durum_k2 = db_conn.execute(
        "SELECT durum FROM yoklama_kayitlari WHERE ders_oturumu_id = ? AND kisi_id = ?",
        (oturum_id, k2),
    ).fetchone()["durum"]
    assert durum_k2 == "gelmedi"


def test_riza_vermeyen_kisi_sisteme_kaydedilemez(db_conn):
    with pytest.raises(ValueError, match="rızası vermeyen"):
        gonullu_kaydet(db_conn, "2026011", "Rizasiz Kisi", False)

    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute(
            """
            INSERT INTO kisiler (ogrenci_no, ad_soyad, riza_onayi, riza_tarihi)
            VALUES ('2026011', 'Rizasiz Kisi', 0, '2026-12-03')
            """
        )


def test_yanlis_tanima_duzeltme_defterine_islenir(db_conn, ayarlar):
    k_yanlis = gonullu_kaydet(db_conn, "2026012", "Yanlis Taninan", True)
    k_dogru = gonullu_kaydet(db_conn, "2026013", "Gercek Kisi", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")

    kayit = yoklama_kaydet(
        db_conn, oturum_id, k_yanlis, "2026-12-03 09:12:00", ayarlar.yoklama_kurallari
    )
    assert kayit.kayit_id is not None

    duzeltme_id = yoklama_duzelt(
        conn=db_conn,
        yoklama_kaydi_id=kayit.kayit_id,
        degistiren_kullanici="dr.melih",
        yeni_durum="geldi",
        gerekce="Kamera yanlis kisiyi tanidi, gercek kisi zamaninda geldi.",
        yeni_kisi_id=k_dogru,
    )

    guncel = db_conn.execute(
        "SELECT kisi_id, durum, kaynak FROM yoklama_kayitlari WHERE id = ?",
        (kayit.kayit_id,),
    ).fetchone()
    assert guncel["kisi_id"] == k_dogru
    assert guncel["durum"] == "geldi"
    assert guncel["kaynak"] == "duzeltme"

    defter = db_conn.execute(
        "SELECT * FROM duzeltme_defteri WHERE id = ?", (duzeltme_id,)
    ).fetchone()
    assert defter["eski_kisi_id"] == k_yanlis
    assert defter["yeni_kisi_id"] == k_dogru
    assert defter["eski_durum"] == "gec"
    assert defter["yeni_durum"] == "geldi"


def test_duzeltme_gerekcesi_kisa_ise_reddedilir(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026014", "Test Kisi", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    kayit = yoklama_kaydet(
        db_conn, oturum_id, k1, "2026-12-03 09:02:00", ayarlar.yoklama_kurallari
    )

    with pytest.raises(ValueError, match="en az 5 karakter"):
        yoklama_duzelt(
            db_conn,
            kayit.kayit_id,
            "admin",
            "gec",
            "yok",
        )


def test_ayni_kisi_on_kez_okutuldugunda_tek_satir_kalir(db_conn, ayarlar):
    kisi_id = gonullu_kaydet(db_conn, "2026015", "On Kez Kisi", True, [0.3, 0.3, 0.3])
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    servis = YoklamaServisi(db_conn, ayarlar, FakeRecognizer())

    islemler = [
        servis.kareden_yoklama_al(
            oturum_id, [[0.3, 0.3, 0.3]], f"2026-12-03 09:{dk:02d}:00"
        ).sonuclar[0].islem
        for dk in range(10)
    ]
    assert islemler[0] == "kaydedildi"
    assert islemler[1:] == ["zaten_alindi"] * 9

    adet = db_conn.execute(
        "SELECT COUNT(*) FROM yoklama_kayitlari WHERE ders_oturumu_id = ? AND kisi_id = ?",
        (oturum_id, kisi_id),
    ).fetchone()[0]
    assert adet == 1


def test_kalite_dusuk_kucuk_yuz_gunluge_yazilir(db_conn, ayarlar, caplog):
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    sahte = FakeRecognizer(
        sabit_sonuclar=[
            TanimaSonucu(
                kisi_id=None,
                ad_soyad=None,
                mesafe=None,
                konum=(10, 30, 30, 10),
                tanindi=False,
                kalite_dusuk=True,
            )
        ]
    )
    servis = YoklamaServisi(db_conn, ayarlar, sahte)
    with caplog.at_level("WARNING"):
        sonuc = servis.kareden_yoklama_al(oturum_id, "sahte_kare", "2026-12-03 09:05:00")

    assert sonuc.sonuclar[0].islem == "kalite_dusuk"
    assert "kalite_dusuk" in caplog.text


def test_duzeltme_defteri_append_only_update_delete_engeller(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026016", "Append Only Kisi", True)
    oturum_id = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    kayit = yoklama_kaydet(
        db_conn, oturum_id, k1, "2026-12-03 09:12:00", ayarlar.yoklama_kurallari
    )
    duzeltme_id = yoklama_duzelt(
        db_conn,
        kayit.kayit_id,
        "hoca",
        "geldi",
        "Saat senkronizasyonu nedeniyle düzeltildi.",
    )

    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db_conn.execute(
            "UPDATE duzeltme_defteri SET gerekce = 'degisti' WHERE id = ?",
            (duzeltme_id,),
        )
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db_conn.execute("DELETE FROM duzeltme_defteri WHERE id = ?", (duzeltme_id,))
