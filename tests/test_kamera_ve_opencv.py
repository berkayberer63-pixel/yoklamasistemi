"""OpenCVRecognizer ve tarayıcı canlı kamera endpoint testleri."""

from __future__ import annotations

import base64

import cv2
import numpy as np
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
from src.recognizer import GaleriKaydi, OpenCVRecognizer, opencv_yuz_konumlari
from src.web.app import create_app


def _sahte_base64_jpeg() -> str:
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    kodlu = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{kodlu}"


def test_opencv_vektor_cikarimi_ve_eslesme():
    tanıyıcı = OpenCVRecognizer()
    sentetik_yuz = np.full((120, 120, 3), 140, dtype=np.uint8)
    cv2.circle(sentetik_yuz, (45, 45), 8, (40, 40, 40), -1)
    cv2.circle(sentetik_yuz, (75, 45), 8, (40, 40, 40), -1)

    vektor = tanıyıcı._yuzden_vektor_cikar(sentetik_yuz, (10, 110, 110, 10))
    assert len(vektor) == 128

    galeri = [GaleriKaydi(kisi_id=1, ad_soyad="OpenCV Kisi", vektor=vektor)]
    # Liste (vektör) moduyla 1:N karşılaştırma
    sonuclar = tanıyıcı.karedeki_yuzleri_tani([vektor], galeri, esik_mesafe=0.55)
    assert len(sonuclar) == 1
    assert sonuclar[0].tanindi is True
    assert sonuclar[0].kisi_id == 1


@pytest.fixture
def kamera_client(tmp_path, monkeypatch):
    db_yolu = tmp_path / "kamera_test.db"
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
            rapor_klasoru=str(tmp_path / "reports"),
            yuz_verisi_klasoru=str(tmp_path / "faces"),
        ),
        mahremiyet=MahremiyetAyarlari(
            riza_zorunlu=True,
            raporda_bulaniklastir=True,
        ),
    )

    tanıyıcı = OpenCVRecognizer()
    # Testlerde gerçek insan yüzü olmayan siyah karede deterministik yüz satırı döndür
    sahte_satir = np.array([[10, 10, 80, 80, 30, 35, 60, 35, 45, 55, 32, 70, 58, 70, 0.99]], dtype=np.float32)
    monkeypatch.setattr("src.recognizer._yunet_yuz_satirlari", lambda kare: sahte_satir)
    monkeypatch.setattr(
        "src.recognizer.opencv_yuz_konumlari",
        lambda kare: [(10, 90, 90, 10)],
    )

    app = create_app(db_yolu=db_yolu, ayarlar=ayarlar, recognizer=tanıyıcı)
    app.config["TESTING"] = True

    conn = baglanti_ac(db_yolu)
    try:
        kullanici_olustur(conn, "hoca", "parola123", "Dr. Kamera")
    finally:
        conn.close()

    with app.test_client() as client:
        client.post(
            "/giris",
            data={"kullanici_adi": "hoca", "parola": "parola123"},
        )
        yield client, db_yolu


def test_web_kamera_base64_yoklama_endpoint(kamera_client):
    client, db_yolu = kamera_client
    kare_data = _sahte_base64_jpeg()

    # Kameradan yüz yakalayarak gönüllü kaydet
    kayit_yanit = client.post(
        "/gonulluler",
        data={
            "ogrenci_no": "2026801",
            "ad_soyad": "Kamera Gonullu",
            "kamera_goruntu": kare_data,
            "riza_onayi": "1",
        },
        follow_redirects=True,
    )
    assert kayit_yanit.status_code == 200
    assert "rıza onayıyla gönüllü listesine eklendi".encode("utf-8") in kayit_yanit.data

    # Oturum aç ve canlı kamera endpointine aynı kareyi gönder
    client.post(
        "/oturumlar",
        data={
            "ders_kodu": "BM222",
            "oturum_adi": "Kamera Test",
            "baslangic_zamani": "2026-12-03T09:00",
        },
    )

    y1 = client.post(
        "/oturumlar/1/yoklama_kamera",
        json={"goruntu": kare_data, "yoklama_zamani": "2026-12-03T09:05"},
    )
    assert y1.status_code == 200
    veri1 = y1.get_json()
    assert veri1["algilanan_yuz_sayisi"] == 1
    assert veri1["sonuclar"][0]["islem"] == "kaydedildi"
    assert veri1["sonuclar"][0]["durum"] == "geldi"

    # İkinci kez aynı kameradan gönder -> DB UNIQUE ile zaten_alindi
    y2 = client.post(
        "/oturumlar/1/yoklama_kamera",
        json={"goruntu": kare_data, "yoklama_zamani": "2026-12-03T09:08"},
    )
    veri2 = y2.get_json()
    assert veri2["sonuclar"][0]["islem"] == "zaten_alindi"


def test_web_gonullu_kamera_yuz_yoksa_reddeder(kamera_client, monkeypatch):
    client, db_yolu = kamera_client
    monkeypatch.setattr("src.recognizer._yunet_yuz_satirlari", lambda kare: None)
    monkeypatch.setattr("src.recognizer.opencv_yuz_konumlari", lambda kare: [])

    yanit = client.post(
        "/gonulluler",
        data={
            "ogrenci_no": "2026802",
            "ad_soyad": "Yuzsuz Kare",
            "kamera_goruntu": _sahte_base64_jpeg(),
            "riza_onayi": "1",
        },
        follow_redirects=True,
    )
    assert "Görüntüde yüz algılanamadı".encode("utf-8") in yanit.data

    conn = baglanti_ac(db_yolu)
    adet = conn.execute("SELECT COUNT(*) FROM kisiler").fetchone()[0]
    conn.close()
    assert adet == 0


def test_opencv_yuz_konumlari_hata_vermez():
    bos_kare = np.zeros((160, 160, 3), dtype=np.uint8)
    konumlar = opencv_yuz_konumlari(bos_kare)
    assert isinstance(konumlar, list)
    assert konumlar == []
