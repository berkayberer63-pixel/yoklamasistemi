"""pandas ve openpyxl ile oturum katılım, dönem devamsızlık ve düzeltme defteri raporlama modülü."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.db import kisi_devamsizlik_ozeti


def oturum_katilim_listesi_df(
    conn: sqlite3.Connection,
    ders_oturumu_id: int | None = None,
) -> pd.DataFrame:
    """Oturum bazlı katılım listesini DataFrame olarak döndürür."""
    sorgu = """
        SELECT
            d.id AS oturum_id,
            d.ders_kodu,
            d.oturum_adi,
            d.baslangic_zamani,
            k.ogrenci_no,
            k.ad_soyad,
            y.yoklama_zamani,
            y.gecikme_dakika,
            y.durum,
            y.tanima_mesafesi,
            y.kaynak
        FROM yoklama_kayitlari y
        JOIN ders_oturumlari d ON d.id = y.ders_oturumu_id
        JOIN kisiler k ON k.id = y.kisi_id
    """
    parametreler: tuple[object, ...] = ()
    if ders_oturumu_id is not None:
        sorgu += " WHERE d.id = ?"
        parametreler = (ders_oturumu_id,)

    sorgu += " ORDER BY d.baslangic_zamani ASC, k.ogrenci_no ASC"

    satirlar = [dict(s) for s in conn.execute(sorgu, parametreler).fetchall()]
    sutunlar = [
        "oturum_id",
        "ders_kodu",
        "oturum_adi",
        "baslangic_zamani",
        "ogrenci_no",
        "ad_soyad",
        "yoklama_zamani",
        "gecikme_dakika",
        "durum",
        "tanima_mesafesi",
        "kaynak",
    ]
    if not satirlar:
        return pd.DataFrame(columns=sutunlar)
    return pd.DataFrame(satirlar, columns=sutunlar)


def donem_devamsizlik_ozeti_df(conn: sqlite3.Connection) -> pd.DataFrame:
    """Kişi bazlı dönem devamsızlık özetini ham sayılar ve yüzdelerle döndürür."""
    ham_ozet = kisi_devamsizlik_ozeti(conn)
    satirlar: list[dict[str, object]] = []

    for kayit in ham_ozet:
        toplam = int(kayit["kayitli_oturum"])
        geldi = int(kayit["geldi"])
        gec = int(kayit["gec"])
        gelmedi = int(kayit["gelmedi"])
        katilim = geldi + gec

        if toplam == 0:
            katilim_yuzde: object = "Veri yok"
            devamsizlik_yuzde: object = "Veri yok"
            gec_yuzde: object = "Veri yok"
        else:
            katilim_yuzde = round((katilim / toplam) * 100.0, 2)
            devamsizlik_yuzde = round((gelmedi / toplam) * 100.0, 2)
            gec_yuzde = round((gec / toplam) * 100.0, 2)

        satirlar.append(
            {
                "ogrenci_no": kayit["ogrenci_no"],
                "ad_soyad": kayit["ad_soyad"],
                "toplam_oturum": toplam,
                "geldi_sayisi": geldi,
                "gec_sayisi": gec,
                "gelmedi_sayisi": gelmedi,
                "katilim_sayisi": katilim,
                "katilim_yuzdesi": katilim_yuzde,
                "devamsizlik_yuzdesi": devamsizlik_yuzde,
                "gec_kalma_yuzdesi": gec_yuzde,
            }
        )

    sutunlar = [
        "ogrenci_no",
        "ad_soyad",
        "toplam_oturum",
        "geldi_sayisi",
        "gec_sayisi",
        "gelmedi_sayisi",
        "katilim_sayisi",
        "katilim_yuzdesi",
        "devamsizlik_yuzdesi",
        "gec_kalma_yuzdesi",
    ]
    if not satirlar:
        return pd.DataFrame(columns=sutunlar)
    return pd.DataFrame(satirlar, columns=sutunlar)


def duzeltme_defteri_df(conn: sqlite3.Connection) -> pd.DataFrame:
    """Düzeltme defteri kayıtlarını oturum ve kişi bilgileriyle döndürür."""
    satirlar = [
        dict(s)
        for s in conn.execute(
            """
            SELECT
                dd.id AS duzeltme_id,
                dd.yoklama_kaydi_id,
                d.ders_kodu,
                d.oturum_adi,
                dd.degistiren_kullanici,
                ek.ad_soyad AS eski_kisi,
                yk_kisi.ad_soyad AS yeni_kisi,
                dd.eski_durum,
                dd.yeni_durum,
                dd.gerekce,
                dd.degisiklik_zamani
            FROM duzeltme_defteri dd
            JOIN yoklama_kayitlari y ON y.id = dd.yoklama_kaydi_id
            JOIN ders_oturumlari d ON d.id = y.ders_oturumu_id
            LEFT JOIN kisiler ek ON ek.id = dd.eski_kisi_id
            LEFT JOIN kisiler yk_kisi ON yk_kisi.id = dd.yeni_kisi_id
            ORDER BY dd.degisiklik_zamani ASC, dd.id ASC
            """
        ).fetchall()
    ]
    sutunlar = [
        "duzeltme_id",
        "yoklama_kaydi_id",
        "ders_kodu",
        "oturum_adi",
        "degistiren_kullanici",
        "eski_kisi",
        "yeni_kisi",
        "eski_durum",
        "yeni_durum",
        "gerekce",
        "degisiklik_zamani",
    ]
    if not satirlar:
        return pd.DataFrame(columns=sutunlar)
    return pd.DataFrame(satirlar, columns=sutunlar)


def csv_disa_aktar(df: pd.DataFrame, dosya_yolu: str | Path) -> Path:
    """Verilen DataFrame'i UTF-8 BOM ile CSV olarak kaydeder."""
    hedef = Path(dosya_yolu)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(hedef, index=False, encoding="utf-8-sig")
    return hedef


def _excel_sayfa_bicimlendir(ws) -> None:
    """openpyxl çalışma sayfasına başlık stili, dondurma ve sütun genişliği uygular."""
    baslik_dolgu = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    baslik_font = Font(color="FFFFFF", bold=True)

    for hucre in ws[1]:
        hucre.fill = baslik_dolgu
        hucre.font = baslik_font
        hucre.alignment = Alignment(horizontal="center", vertical="center")

    ws.freeze_panes = "A2"

    for sutun in ws.columns:
        sutun_harfi = get_column_letter(sutun[0].column)
        max_uzunluk = max((len(str(h.value or "")) for h in sutun), default=10)
        ws.column_dimensions[sutun_harfi].width = min(max(max_uzunluk + 4, 12), 45)


def excel_rapor_olustur(conn: sqlite3.Connection, dosya_yolu: str | Path) -> Path:
    """3 sayfalı (Dönem Özeti, Oturum Listesi, Düzeltme Defteri) Excel raporu üretir."""
    hedef = Path(dosya_yolu)
    hedef.parent.mkdir(parents=True, exist_ok=True)

    ozet_df = donem_devamsizlik_ozeti_df(conn)
    katilim_df = oturum_katilim_listesi_df(conn)
    duzeltme_df = duzeltme_defteri_df(conn)

    with pd.ExcelWriter(hedef, engine="openpyxl") as writer:
        ozet_df.to_excel(writer, sheet_name="Donem_Devamsizlik_Ozeti", index=False)
        katilim_df.to_excel(writer, sheet_name="Oturum_Katilim_Listesi", index=False)
        duzeltme_df.to_excel(writer, sheet_name="Duzeltme_Defteri", index=False)

        for sayfa_adi in writer.sheets:
            _excel_sayfa_bicimlendir(writer.sheets[sayfa_adi])

    return hedef


def tum_raporlari_uret(
    conn: sqlite3.Connection,
    rapor_klasoru: str | Path = "reports",
) -> dict[str, Path]:
    """Tüm CSV ve Excel raporlarını hedef klasöre üretir."""
    klasor = Path(rapor_klasoru)
    klasor.mkdir(parents=True, exist_ok=True)

    ozet_csv = csv_disa_aktar(
        donem_devamsizlik_ozeti_df(conn),
        klasor / "donem_devamsizlik_ozeti.csv",
    )
    katilim_csv = csv_disa_aktar(
        oturum_katilim_listesi_df(conn),
        klasor / "oturum_katilim_listesi.csv",
    )
    duzeltme_csv = csv_disa_aktar(
        duzeltme_defteri_df(conn),
        klasor / "duzeltme_defteri.csv",
    )
    excel_yolu = excel_rapor_olustur(
        conn,
        klasor / "yoklama_donem_raporu.xlsx",
    )

    return {
        "donem_ozeti_csv": ozet_csv,
        "oturum_katilim_csv": katilim_csv,
        "duzeltme_defteri_csv": duzeltme_csv,
        "excel": excel_yolu,
    }
