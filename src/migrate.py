"""Veritabanı şema migration yöneticisi."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.config import ayarlari_yukle
from src.db import baglanti_ac

VARSAYILAN_MIGRATION_KLASORU = Path(__file__).resolve().parent.parent / "migrations"


def migrationlari_uygula(
    db_yolu: str | Path | None = None,
    migration_klasoru: str | Path | None = None,
) -> list[str]:
    """Uygulanmamış SQL migration dosyalarını sırayla uygular ve uygulananları döndürür."""
    hedef_db = (
        db_yolu
        if db_yolu is not None
        else ayarlari_yukle().depolama.veritabani_yolu
    )
    klasor = (
        Path(migration_klasoru)
        if migration_klasoru is not None
        else VARSAYILAN_MIGRATION_KLASORU
    )

    conn = baglanti_ac(hedef_db)
    uygulananlar: list[str] = []
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                versiyon TEXT PRIMARY KEY,
                uygulama_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )
        mevcut = {
            satir["versiyon"]
            for satir in conn.execute("SELECT versiyon FROM schema_migrations").fetchall()
        }

        sql_dosyalari = sorted(klasor.glob("*.sql"))
        for dosya in sql_dosyalari:
            if dosya.name in mevcut:
                continue
            sql_metni = dosya.read_text(encoding="utf-8")
            with conn:
                conn.executescript(sql_metni)
                conn.execute(
                    "INSERT INTO schema_migrations (versiyon) VALUES (?)",
                    (dosya.name,),
                )
            uygulananlar.append(dosya.name)
    finally:
        conn.close()

    return uygulananlar


def main() -> None:
    parser = argparse.ArgumentParser(description="SQLite veritabanı migration çalıştırıcı")
    parser.add_argument(
        "--db-path",
        default=None,
        help="Hedef SQLite dosya yolu (varsayılan: config.json içindeki yol)",
    )
    args = parser.parse_args()
    uygulananlar = migrationlari_uygula(db_yolu=args.db_path)
    if uygulananlar:
        print("Uygulanan migration dosyaları:", ", ".join(uygulananlar))
    else:
        print("Tüm migration dosyaları zaten güncel.")


if __name__ == "__main__":
    main()
