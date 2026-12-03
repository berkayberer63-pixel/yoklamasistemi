"""pandas ve openpyxl raporlama modülü birim testleri."""

from __future__ import annotations

import openpyxl

from src.reports import (
    csv_disa_aktar,
    donem_devamsizlik_ozeti_df,
    duzeltme_defteri_df,
    excel_rapor_olustur,
)
from src.rules import (
    gonullu_kaydet,
    oturum_ac,
    oturumu_kapat,
    yoklama_duzelt,
    yoklama_kaydet,
)


def test_sifir_oturumlu_kisi_nan_uretmez(db_conn):
    gonullu_kaydet(db_conn, "2026901", "Oturumsuz Kisi", True)
    df = donem_devamsizlik_ozeti_df(db_conn)

    assert len(df) == 1
    assert df.loc[0, "toplam_oturum"] == 0
    assert df.loc[0, "katilim_yuzdesi"] == "Veri yok"
    assert df.loc[0, "devamsizlik_yuzdesi"] == "Veri yok"
    assert df.loc[0, "gec_kalma_yuzdesi"] == "Veri yok"
    assert not df.isna().any().any()


def test_donem_devamsizlik_yuzde_hesabi_dogru(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026902", "Test Ogrenci", True)
    o1 = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    o2 = oturum_ac(db_conn, "BM222", "Hafta 2", "2026-12-10 09:00:00")
    o3 = oturum_ac(db_conn, "BM222", "Hafta 3", "2026-12-17 09:00:00")
    o4 = oturum_ac(db_conn, "BM222", "Hafta 4", "2026-12-24 09:00:00")

    yoklama_kaydet(db_conn, o1, k1, "2026-12-03 09:02:00", ayarlar.yoklama_kurallari)
    yoklama_kaydet(db_conn, o2, k1, "2026-12-10 09:12:00", ayarlar.yoklama_kurallari)
    oturumu_kapat(db_conn, o1, "2026-12-03 10:30:00")
    oturumu_kapat(db_conn, o2, "2026-12-10 10:30:00")
    oturumu_kapat(db_conn, o3, "2026-12-17 10:30:00")
    oturumu_kapat(db_conn, o4, "2026-12-24 10:30:00")

    df = donem_devamsizlik_ozeti_df(db_conn)
    assert df.loc[0, "toplam_oturum"] == 4
    assert df.loc[0, "geldi_sayisi"] == 1
    assert df.loc[0, "gec_sayisi"] == 1
    assert df.loc[0, "gelmedi_sayisi"] == 2
    assert df.loc[0, "katilim_yuzdesi"] == 50.0
    assert df.loc[0, "devamsizlik_yuzdesi"] == 50.0
    assert df.loc[0, "gec_kalma_yuzdesi"] == 25.0


def test_csv_ve_excel_rapor_olusturulur(db_conn, ayarlar, tmp_path):
    k1 = gonullu_kaydet(db_conn, "2026903", "Rapor Kisi", True)
    o1 = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    yoklama_kaydet(db_conn, o1, k1, "2026-12-03 09:03:00", ayarlar.yoklama_kurallari)

    csv_yolu = csv_disa_aktar(donem_devamsizlik_ozeti_df(db_conn), tmp_path / "ozet.csv")
    xlsx_yolu = excel_rapor_olustur(db_conn, tmp_path / "rapor.xlsx")

    assert csv_yolu.exists() and csv_yolu.stat().st_size > 0
    assert xlsx_yolu.exists() and xlsx_yolu.stat().st_size > 0

    wb = openpyxl.load_workbook(xlsx_yolu)
    assert wb.sheetnames == [
        "Donem_Devamsizlik_Ozeti",
        "Oturum_Katilim_Listesi",
        "Duzeltme_Defteri",
    ]


def test_duzeltme_defteri_raporu_dolu_doner(db_conn, ayarlar):
    k1 = gonullu_kaydet(db_conn, "2026904", "Duzeltilecek Kisi", True)
    o1 = oturum_ac(db_conn, "BM222", "Hafta 1", "2026-12-03 09:00:00")
    kayit = yoklama_kaydet(
        db_conn, o1, k1, "2026-12-03 09:14:00", ayarlar.yoklama_kurallari
    )
    yoklama_duzelt(
        db_conn,
        kayit.kayit_id,
        "hoca",
        "geldi",
        "Gönüllü zamanında sınıftaydı, sistem geç algıladı.",
    )

    df = duzeltme_defteri_df(db_conn)
    assert len(df) == 1
    assert df.loc[0, "eski_durum"] == "gec"
    assert df.loc[0, "yeni_durum"] == "geldi"
