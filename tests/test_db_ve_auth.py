"""Veritabanı migration, toplulaştırma, Argon2 ve yapılandırma testleri."""

from __future__ import annotations

import json

import pytest

from src.auth import kullanici_dogrula, kullanici_olustur
from src.config import ayarlari_yukle
from src.db import kisi_devamsizlik_ozeti
from src.migrate import migrationlari_uygula
from src.rules import gonullu_kaydet


def test_migration_idempotent_calisir(tmp_path):
    db_yolu = tmp_path / "test.db"
    ilk = migrationlari_uygula(db_yolu=db_yolu)
    ikinci = migrationlari_uygula(db_yolu=db_yolu)

    assert "001_initial_schema.sql" in ilk
    assert ikinci == []


def test_kisi_devamsizlik_ozeti_sifir_oturum_icin_sifir_doner(db_conn):
    gonullu_kaydet(db_conn, "2026100", "Hic Katilmayan", True)
    ozet = kisi_devamsizlik_ozeti(db_conn)

    assert len(ozet) == 1
    assert ozet[0]["kayitli_oturum"] == 0
    assert ozet[0]["geldi"] == 0
    assert ozet[0]["gec"] == 0
    assert ozet[0]["gelmedi"] == 0


def test_argon2_parola_duz_metin_saklanmaz_ve_dogrulanir(db_conn):
    kullanici_olustur(db_conn, "asistan", "GuvenliParola!1", "Test Asistan", "asistan")
    satir = db_conn.execute(
        "SELECT parola_hash FROM kullanicilar WHERE kullanici_adi = 'asistan'"
    ).fetchone()

    assert satir["parola_hash"] != "GuvenliParola!1"
    assert str(satir["parola_hash"]).startswith("$argon2")
    assert kullanici_dogrula(db_conn, "asistan", "GuvenliParola!1") is not None
    assert kullanici_dogrula(db_conn, "asistan", "yanlis") is None


def test_gecersiz_yapilandirma_hata_verir(tmp_path):
    hatali_cfg = tmp_path / "hatali_config.json"
    hatali_cfg.write_text(
        json.dumps(
            {
                "yoklama_kurallari": {
                    "tolerans_dakika": 15,
                    "devamsizlik_siniri_dakika": 10,
                },
                "tanima": {
                    "esik_mesafe": 0.55,
                    "algilama_modeli": "hog",
                    "kamera_indeksi": 0,
                },
                "depolama": {
                    "veritabani_yolu": "data/yoklama.db",
                    "rapor_klasoru": "reports",
                    "yuz_verisi_klasoru": "data/faces",
                },
                "mahremiyet": {
                    "riza_zorunlu": True,
                    "raporda_bulaniklastir": True,
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="devamsizlik_siniri_dakika"):
        ayarlari_yukle(hatali_cfg)
