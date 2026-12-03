"""SQLite veritabanı bağlantı ve toplulaştırma sorguları modülü."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def baglanti_ac(db_yolu: str | Path) -> sqlite3.Connection:
    """SQLite bağlantısı açar, yabancı anahtarları etkinleştirir ve Row factory ayarlar."""
    yol_str = str(db_yolu)
    if yol_str != ":memory:":
        Path(yol_str).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(yol_str)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def oturum_katilim_ozeti(conn: sqlite3.Connection, ders_oturumu_id: int) -> dict[str, int]:
    """Belirli bir ders oturumu için GROUP BY ile katılım özetini döndürür."""
    ozet = {"geldi": 0, "gec": 0, "gelmedi": 0, "toplam": 0}
    satirlar = conn.execute(
        """
        SELECT durum, COUNT(*) AS adet
        FROM yoklama_kayitlari
        WHERE ders_oturumu_id = ?
        GROUP BY durum
        """,
        (ders_oturumu_id,),
    ).fetchall()

    for satir in satirlar:
        durum = satir["durum"]
        adet = int(satir["adet"])
        if durum in ozet:
            ozet[durum] = adet
            ozet["toplam"] += adet

    return ozet


def kisi_devamsizlik_ozeti(conn: sqlite3.Connection) -> list[dict[str, object]]:
    """Tüm aktif/kayıtlı kişiler için GROUP BY ile dönem devamsızlık özetini döndürür."""
    satirlar = conn.execute(
        """
        SELECT
            k.id AS kisi_id,
            k.ogrenci_no AS ogrenci_no,
            k.ad_soyad AS ad_soyad,
            COUNT(y.id) AS kayitli_oturum,
            COALESCE(SUM(CASE WHEN y.durum = 'geldi' THEN 1 ELSE 0 END), 0) AS geldi,
            COALESCE(SUM(CASE WHEN y.durum = 'gec' THEN 1 ELSE 0 END), 0) AS gec,
            COALESCE(SUM(CASE WHEN y.durum = 'gelmedi' THEN 1 ELSE 0 END), 0) AS gelmedi
        FROM kisiler k
        LEFT JOIN yoklama_kayitlari y ON y.kisi_id = k.id
        GROUP BY k.id, k.ogrenci_no, k.ad_soyad
        ORDER BY k.ogrenci_no ASC
        """
    ).fetchall()

    return [
        {
            "kisi_id": int(s["kisi_id"]),
            "ogrenci_no": str(s["ogrenci_no"]),
            "ad_soyad": str(s["ad_soyad"]),
            "kayitli_oturum": int(s["kayitli_oturum"]),
            "geldi": int(s["geldi"]),
            "gec": int(s["gec"]),
            "gelmedi": int(s["gelmedi"]),
        }
        for s in satirlar
    ]
