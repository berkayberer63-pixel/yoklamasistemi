"""Flask web uygulaması entegrasyon testleri."""

from __future__ import annotations

import pytest

from src.auth import kullanici_olustur
from src.config import (
    DepolamaAyarlari,
    MahremiyetAyarlari,
    TanimaAyarlari,
    UygulamaAyarlari,
    YoklamaKuralAyarlari,
)
from src.db import baglanti_ac
from src.recognizer import FakeRecognizer
from src.web.app import create_app


@pytest.fixture
def web_client(tmp_path):
    db_yolu = tmp_path / "web_test.db"
    rapor_klasoru = tmp_path / "reports"
    ayarlar = UygulamaAyarlari(
        yoklama_kurallari=YoklamaKuralAyarlari(
            tolerans_dakika=10,
            devamsizlik_siniri_dakika=20,
        ),
        tanima=TanimaAyarlari(
            esik_mesafe=0.55,
            algilama_modeli="hog",
            kamera_indeksi=0,
        ),
        depolama=DepolamaAyarlari(
            veritabani_yolu=str(db_yolu),
            rapor_klasoru=str(rapor_klasoru),
            yuz_verisi_klasoru=str(tmp_path / "faces"),
        ),
        mahremiyet=MahremiyetAyarlari(
            riza_zorunlu=True,
            raporda_bulaniklastir=True,
        ),
    )
    app = create_app(db_yolu=db_yolu, ayarlar=ayarlar, recognizer=FakeRecognizer())
    app.config["TESTING"] = True

    conn = baglanti_ac(db_yolu)
    try:
        kullanici_olustur(conn, "hoca", "parola123", "Dr. Test")
    finally:
        conn.close()

    with app.test_client() as client:
        yield client, db_yolu


def _giris_yap(client):
    return client.post(
        "/giris",
        data={"kullanici_adi": "hoca", "parola": "parola123"},
        follow_redirects=True,
    )


def test_giris_yapmadan_panela_erisilemez(web_client):
    client, _ = web_client
    yanit = client.get("/", follow_redirects=False)
    assert yanit.status_code == 302
    assert "/giris" in yanit.headers["Location"]


def test_argon2_giris_basarili_ve_hatali(web_client):
    client, _ = web_client
    hatali = client.post(
        "/giris",
        data={"kullanici_adi": "hoca", "parola": "yanlis"},
    )
    assert hatali.status_code == 401

    basarili = _giris_yap(client)
    assert basarili.status_code == 200
    assert "Gösterge Paneli".encode("utf-8") in basarili.data or "Aktif Yapılandırma".encode("utf-8") in basarili.data


def test_web_riza_olmadan_gonullu_reddedilir(web_client):
    client, db_yolu = web_client
    _giris_yap(client)

    yanit = client.post(
        "/gonulluler",
        data={"ogrenci_no": "2026501", "ad_soyad": "Rizasiz Test"},
        follow_redirects=True,
    )
    assert yanit.status_code == 200
    assert "Kayıt başarısız".encode("utf-8") in yanit.data

    conn = baglanti_ac(db_yolu)
    adet = conn.execute("SELECT COUNT(*) FROM kisiler").fetchone()[0]
    conn.close()
    assert adet == 0


def test_web_oturum_ac_coklu_yuz_ve_cift_kayit_engeli(web_client):
    client, db_yolu = web_client
    _giris_yap(client)

    client.post(
        "/gonulluler",
        data={"ogrenci_no": "2026502", "ad_soyad": "Gonullu A", "riza_onayi": "1"},
    )
    client.post(
        "/gonulluler",
        data={"ogrenci_no": "2026503", "ad_soyad": "Gonullu B", "riza_onayi": "1"},
    )

    client.post(
        "/oturumlar",
        data={
            "ders_kodu": "BM222",
            "oturum_adi": "Web Test Oturumu",
            "baslangic_zamani": "2026-12-03T09:00",
        },
    )

    # İki kişiyi aynı karede okut
    y1 = client.post(
        "/oturumlar/1/yoklama",
        data={"yoklama_zamani": "2026-12-03T09:05", "kisi_ids": ["1", "2"]},
        follow_redirects=True,
    )
    assert "2 kaydedildi, 0 zaten alındı".encode("utf-8") in y1.data

    # Aynı kişiyi tekrar okut -> çift kayıt engeli
    y2 = client.post(
        "/oturumlar/1/yoklama",
        data={"yoklama_zamani": "2026-12-03T09:12", "kisi_ids": ["1"]},
        follow_redirects=True,
    )
    assert "0 kaydedildi, 1 zaten alındı".encode("utf-8") in y2.data

    conn = baglanti_ac(db_yolu)
    adet = conn.execute("SELECT COUNT(*) FROM yoklama_kayitlari").fetchone()[0]
    conn.close()
    assert adet == 2


def test_web_duzeltme_defteri_kaydi(web_client):
    client, db_yolu = web_client
    _giris_yap(client)

    client.post(
        "/gonulluler",
        data={"ogrenci_no": "2026504", "ad_soyad": "Gonullu C", "riza_onayi": "1"},
    )
    client.post(
        "/oturumlar",
        data={
            "ders_kodu": "BM222",
            "oturum_adi": "Duzeltme Oturumu",
            "baslangic_zamani": "2026-12-03T09:00",
        },
    )
    client.post(
        "/oturumlar/1/yoklama",
        data={"yoklama_zamani": "2026-12-03T09:15", "kisi_ids": ["1"]},
    )

    yanit = client.post(
        "/duzeltmeler/ekle",
        data={
            "yoklama_kaydi_id": "1",
            "yeni_durum": "geldi",
            "gerekce": "Saat farkı nedeniyle web üzerinden düzeltildi.",
        },
        follow_redirects=True,
    )
    assert yanit.status_code == 200
    assert "düzeltme defterine kaydedildi".encode("utf-8") in yanit.data

    conn = baglanti_ac(db_yolu)
    defter_adet = conn.execute("SELECT COUNT(*) FROM duzeltme_defteri").fetchone()[0]
    conn.close()
    assert defter_adet == 1


def test_web_csv_ve_excel_rapor_indirilir(web_client):
    client, _ = web_client
    _giris_yap(client)

    client.post(
        "/gonulluler",
        data={"ogrenci_no": "2026505", "ad_soyad": "Rapor Ogrenci", "riza_onayi": "1"},
    )

    csv_yanit = client.get("/raporlar/indir/donem_ozeti_csv")
    assert csv_yanit.status_code == 200
    assert "Rapor Ogrenci".encode("utf-8") in csv_yanit.data

    xlsx_yanit = client.get("/raporlar/indir/excel")
    assert xlsx_yanit.status_code == 200
    assert len(xlsx_yanit.data) > 0
