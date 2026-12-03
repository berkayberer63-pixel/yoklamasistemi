"""En az 6 sahte ders oturumu, rızalı gönüllüler, dolu düzeltme defteri ve CSV/Excel rapor üreteci."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

from src.auth import kullanici_olustur
from src.config import ayarlari_yukle
from src.db import baglanti_ac
from src.migrate import migrationlari_uygula
from src.recognizer import FakeRecognizer
from src.reports import (
    donem_devamsizlik_ozeti_df,
    duzeltme_defteri_df,
    tum_raporlari_uret,
)
from src.rules import (
    YoklamaServisi,
    gonullu_kaydet,
    kisi_siniflarini_guncelle,
    oturum_ac,
    oturumu_kapat,
    yoklama_duzelt,
)


def ornek_veriyi_doldur(db_yolu: str | Path | None = None, sifirla: bool = False) -> dict[str, Path]:
    """6 sahte oturumluk örnek veriyi oluşturur ve CSV/Excel raporlarını üretir."""
    ayarlar = ayarlari_yukle()
    hedef_db = Path(db_yolu) if db_yolu is not None else Path(ayarlar.depolama.veritabani_yolu)

    if sifirla and hedef_db.exists():
        hedef_db.unlink()

    migrationlari_uygula(db_yolu=hedef_db)
    conn = baglanti_ac(hedef_db)

    try:
        mevcut_oturum = conn.execute("SELECT COUNT(*) FROM ders_oturumlari").fetchone()[0]
        if mevcut_oturum > 0:
            return tum_raporlari_uret(conn, ayarlar.depolama.rapor_klasoru)

        hoca_id = kullanici_olustur(
            conn, "hoca", "yoklama2026", "Dr. Melih Ersen", "ogretim_uyesi"
        )
        kullanici_olustur(
            conn, "asistan", "asistan2026", "Ars. Gor. Deniz Ak", "asistan"
        )

        # 7 aktif rızalı gönüllü (vektörleri birbirinden ayrık)
        gonulluler = [
            ("2026001", "Gonullu 01 (Ayse K.)", [0.10, 0.10, 0.10]),
            ("2026002", "Gonullu 02 (Mehmet T.)", [0.25, 0.25, 0.25]),
            ("2026003", "Gonullu 03 (Zeynep S.)", [0.40, 0.40, 0.40]),
            ("2026004", "Gonullu 04 (Can B.)", [0.55, 0.55, 0.55]),
            ("2026005", "Gonullu 05 (Ece D.)", [0.70, 0.70, 0.70]),
            ("2026006", "Gonullu 06 (Emre Y.)", [0.85, 0.85, 0.85]),
            ("2026007", "Gonullu 07 (Selin A.)", [1.00, 1.00, 1.00]),
        ]
        kisi_ids: list[int] = []
        vektorler: list[list[float]] = []
        sinif_satirlari = conn.execute("SELECT id, kod FROM siniflar").fetchall()
        sinif_map = {str(s["kod"]): int(s["id"]) for s in sinif_satirlari}
        for idx, (no, ad, vek) in enumerate(gonulluler):
            kid = gonullu_kaydet(conn, no, ad, True, vek)
            kisi_ids.append(kid)
            vektorler.append(vek)
            atanacak = [sinif_map["BM222"]] if "BM222" in sinif_map else []
            if idx % 2 == 0 and "BM202" in sinif_map:
                atanacak.append(sinif_map["BM202"])
            if idx % 3 == 0 and "BM327" in sinif_map:
                atanacak.append(sinif_map["BM327"])
            if atanacak:
                kisi_siniflarini_guncelle(conn, kid, atanacak)

        servis = YoklamaServisi(conn, ayarlar, FakeRecognizer())

        # 6 sahte ders oturumu (her hafta 1 oturum)
        oturum_senaryolari = [
            ("Hafta 1 - Giris ve Sema", [2, 4, 12, 5, 18, None, 0]),
            ("Hafta 2 - UNIQUE Kisit", [0, 14, 3, None, 6, 22, 8]),
            ("Hafta 3 - Birim Testleri", [5, 8, None, 11, 4, 19, None]),
            ("Hafta 4 - Coklu Yuz", [1, 16, 7, 9, None, 3, 13]),
            ("Hafta 5 - Raporlama", [3, None, 10, 15, 2, 7, 25]),
            ("Hafta 6 - Degerlendirme", [0, 6, 13, 4, 9, None, 1]),
        ]

        ilk_baslangic = datetime(2026, 10, 19, 9, 0, 0)
        kayit_haritasi: dict[tuple[int, int], int] = {}

        for hafta_idx, (oturum_adi, gecikmeler) in enumerate(oturum_senaryolari):
            baslangic = ilk_baslangic + timedelta(days=7 * hafta_idx)
            oturum_id = oturum_ac(conn, "BM222", oturum_adi, baslangic, hoca_id)

            for kisi_idx, dk in enumerate(gecikmeler):
                if dk is None:
                    continue
                yoklama_zamani = baslangic + timedelta(minutes=dk)
                sonuc = servis.kareden_yoklama_al(
                    oturum_id,
                    [vektorler[kisi_idx]],
                    yoklama_zamani,
                    kaynak="kamera",
                )
                if sonuc.sonuclar and sonuc.sonuclar[0].kayit_id is not None:
                    kayit_haritasi[(hafta_idx, kisi_idx)] = sonuc.sonuclar[0].kayit_id

            # Çift kayıt engeli denemesi (Hafta 1'de Gonullu 01 tekrar kameraya bakar)
            if hafta_idx == 0:
                servis.kareden_yoklama_al(
                    oturum_id,
                    [vektorler[0]],
                    baslangic + timedelta(minutes=9),
                    kaynak="kamera",
                )

            oturumu_kapat(conn, oturum_id, baslangic + timedelta(minutes=90))

        # 8. gönüllü: hiç oturuma katılmamış kişi (NaN koruması testi için oturumlar kapandıktan sonra eklenir)
        gonullu_kaydet(conn, "2026008", "Gonullu 08 (Yeni Kayit)", True, [1.20, 1.20, 1.20])

        # Düzeltme defterini doldur (4 gerçekçi düzeltme kaydı)
        yoklama_duzelt(
            conn,
            kayit_haritasi[(0, 2)],
            "hoca",
            "geldi",
            "Gönüllü 03 sınıftaydı, kamera 12. dakikada ikinci geçişte yakaladı.",
        )
        yoklama_duzelt(
            conn,
            kayit_haritasi[(1, 5)],
            "hoca",
            "gec",
            "Gönüllü 06 20. dakikadan önce kapıdaydı, saat senkronizasyonu düzeltildi.",
        )
        yoklama_duzelt(
            conn,
            kayit_haritasi[(2, 3)],
            "asistan",
            "geldi",
            "Gönüllü 04 zamanında geldi, ilk karede ışık yansıması nedeniyle tanınamadı.",
        )
        yoklama_duzelt(
            conn,
            kayit_haritasi[(4, 6)],
            "hoca",
            "gec",
            "Gönüllü 07 mazeretli gecikme nedeniyle devamsız yerine geç olarak işlendi.",
        )

        raporlar = tum_raporlari_uret(conn, ayarlar.depolama.rapor_klasoru)

        print("Dönem Devamsızlık Özeti:")
        print(donem_devamsizlik_ozeti_df(conn).to_string(index=False))
        print("\nDüzeltme Defteri:")
        print(duzeltme_defteri_df(conn).to_string(index=False))
        return raporlar
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="6 sahte oturumlu örnek veri ve rapor üreteci")
    parser.add_argument("--db-path", default=None, help="Hedef SQLite veritabanı yolu")
    parser.add_argument("--sifirla", action="store_true", help="Mevcut veritabanını silip baştan oluştur")
    args = parser.parse_args()

    raporlar = ornek_veriyi_doldur(db_yolu=args.db_path, sifirla=args.sifirla)
    print("\nÜretilen Raporlar:")
    for ad, yol in raporlar.items():
        print(f" - {ad}: {yol}")


if __name__ == "__main__":
    main()
