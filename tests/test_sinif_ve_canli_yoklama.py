"""Çoklu sınıf atama, sınıfa göre yoklama bitirme ve canlı tablo güncelleme testleri."""

from __future__ import annotations

import base64

import cv2
import numpy as np

from src.auth import kullanici_olustur
from src.config import (
    DepolamaAyarlari,
    MahremiyetAyarlari,
    TanimaAyarlari,
    UygulamaAyarlari,
    YoklamaKuralAyarlari,
)
from src.db import baglanti_ac
from src.recognizer import OpenCVRecognizer
from src.rules import (
    gonullu_kaydet,
    kisi_siniflarini_guncelle,
    oturum_ac,
    oturumu_kapat,
    sinif_olustur,
    yoklama_kaydet,
)
from src.web.app import create_app


def test_kisi_birden_fazla_sinifa_eklenebilir(db_conn):
    k1 = gonullu_kaydet(db_conn, "2026980", "Cok Sinifli Ogrenci", True)
    s1 = sinif_olustur(db_conn, "BM401", "Yapay Zeka")
    s2 = sinif_olustur(db_conn, "BM402", "Derin Ogrenme")

    kisi_siniflarini_guncelle(db_conn, k1, [s1, s2])
    siniflar = [
        r[0]
        for r in db_conn.execute(
            "SELECT sinif_id FROM kisi_sinif WHERE kisi_id = ? ORDER BY sinif_id",
            (k1,),
        ).fetchall()
    ]
    assert siniflar == [s1, s2]


def test_oturumu_kapat_secilen_sinifa_gore_gelmedi_yazar(db_conn, ayarlar):
    k_bm202 = gonullu_kaydet(db_conn, "2026981", "BM202 Ogrenci", True)
    k_bm327 = gonullu_kaydet(db_conn, "2026982", "Sadece BM327", True)

    s_bm202 = db_conn.execute("SELECT id FROM siniflar WHERE kod = 'BM202'").fetchone()[0]
    s_bm327 = db_conn.execute("SELECT id FROM siniflar WHERE kod = 'BM327'").fetchone()[0]
    kisi_siniflarini_guncelle(db_conn, k_bm202, [s_bm202])
    kisi_siniflarini_guncelle(db_conn, k_bm327, [s_bm327])

    oturum_id = oturum_ac(db_conn, "BM202", "Sinif Bazli Kapatma", "2026-12-03 09:00:00")
    eklenen = oturumu_kapat(db_conn, oturum_id, "2026-12-03 10:30:00", sinif_id=s_bm202)
    assert eklenen == 1

    kayitlar = db_conn.execute(
        "SELECT kisi_id, durum FROM yoklama_kayitlari WHERE ders_oturumu_id = ?",
        (oturum_id,),
    ).fetchall()
    assert len(kayitlar) == 1
    assert kayitlar[0]["kisi_id"] == k_bm202
    assert kayitlar[0]["durum"] == "gelmedi"


def test_web_sinif_olustur_atama_ve_yoklama_bitir(tmp_path, monkeypatch):
    db_yolu = tmp_path / "sinif_web.db"
    ayarlar = UygulamaAyarlari(
        yoklama_kurallari=YoklamaKuralAyarlari(tolerans_dakika=10, devamsizlik_siniri_dakika=20),
        tanima=TanimaAyarlari(esik_mesafe=0.55, algilama_modeli="hog", kamera_indeksi=0),
        depolama=DepolamaAyarlari(
            veritabani_yolu=str(db_yolu),
            rapor_klasoru=str(tmp_path / "reports"),
            yuz_verisi_klasoru=str(tmp_path / "faces"),
        ),
        mahremiyet=MahremiyetAyarlari(riza_zorunlu=True, raporda_bulaniklastir=True),
    )

    tanıyıcı = OpenCVRecognizer()
    sahte_satir = np.array([[10, 10, 80, 80, 30, 35, 60, 35, 45, 55, 32, 70, 58, 70, 0.99]], dtype=np.float32)
    monkeypatch.setattr("src.recognizer._yunet_yuz_satirlari", lambda kare: sahte_satir)

    app = create_app(db_yolu=db_yolu, ayarlar=ayarlar, recognizer=tanıyıcı)
    app.config["TESTING"] = True

    conn = baglanti_ac(db_yolu)
    try:
        kullanici_olustur(conn, "hoca", "parola123", "Dr. Sinif")
    finally:
        conn.close()

    img = np.zeros((100, 100, 3), dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", img)
    kare_b64 = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    with app.test_client() as client:
        client.post("/giris", data={"kullanici_adi": "hoca", "parola": "parola123"})

        # Yeni sınıf ekle
        client.post("/siniflar", data={"kod": "BM501", "ad": "Robotik"})

        # 2 öğrenci kaydet ve BM501 sınıfına ekle
        client.post(
            "/gonulluler",
            data={
                "ogrenci_no": "2026991",
                "ad_soyad": "Gelen Ogrenci",
                "kamera_goruntu": kare_b64,
                "riza_onayi": "1",
                "sinif_ids": ["4"],
            },
        )
        client.post(
            "/gonulluler",
            data={
                "ogrenci_no": "2026992",
                "ad_soyad": "Gelmeyen Ogrenci",
                "riza_onayi": "1",
                "sinif_ids": ["4"],
            },
        )

        # Oturum aç ve otomatik kamera ucuna kare gönder
        client.post(
            "/oturumlar",
            data={"ders_kodu": "BM501", "oturum_adi": "Canli Sinif", "baslangic_zamani": "2026-12-03T09:00"},
        )
        cam_res = client.post(
            "/oturumlar/1/yoklama_kamera",
            json={"goruntu": kare_b64, "yoklama_zamani": "2026-12-03T09:04"},
        ).get_json()
        assert len(cam_res["kayitlar"]) == 1
        assert cam_res["kayitlar"][0]["ad_soyad"] == "Gelen Ogrenci"

        # Seçili sınıfla (BM501 id=4) yoklamayı bitir -> Gelmeyen Ogrenci 'gelmedi' olmalı
        client.post("/oturumlar/1/kapat", data={"sinif_id": "4"})

        conn2 = baglanti_ac(db_yolu)
        durumlar = {
            r["ad_soyad"]: r["durum"]
            for r in conn2.execute(
                """
                SELECT k.ad_soyad, y.durum
                FROM yoklama_kayitlari y
                JOIN kisiler k ON k.id = y.kisi_id
                WHERE y.ders_oturumu_id = 1
                """
            ).fetchall()
        }
        conn2.close()
        assert durumlar["Gelen Ogrenci"] == "geldi"
        assert durumlar["Gelmeyen Ogrenci"] == "gelmedi"
