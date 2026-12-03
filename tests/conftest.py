"""Ortak pytest fixture tanımları."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import (
    DepolamaAyarlari,
    MahremiyetAyarlari,
    TanimaAyarlari,
    UygulamaAyarlari,
    YoklamaKuralAyarlari,
)
from src.db import baglanti_ac

MIGRATION_KLASORU = Path(__file__).resolve().parent.parent / "migrations"


@pytest.fixture
def ayarlar() -> UygulamaAyarlari:
    """Testler için standart uygulama yapılandırması."""
    return UygulamaAyarlari(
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
            veritabani_yolu=":memory:",
            rapor_klasoru="reports",
            yuz_verisi_klasoru="data/faces",
        ),
        mahremiyet=MahremiyetAyarlari(
            riza_zorunlu=True,
            raporda_bulaniklastir=True,
        ),
    )


@pytest.fixture
def db_conn():
    """Bellek içi SQLite bağlantısı açar ve tüm migration dosyalarını uygular."""
    conn = baglanti_ac(":memory:")
    for sql_dosyasi in sorted(MIGRATION_KLASORU.glob("*.sql")):
        conn.executescript(sql_dosyasi.read_text(encoding="utf-8"))
    try:
        yield conn
    finally:
        conn.close()
