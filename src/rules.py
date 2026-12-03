"""Tek merkezli yoklama iş kuralları modülü."""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.config import UygulamaAyarlari, YoklamaKuralAyarlari
from src.recognizer import BaseRecognizer, GaleriKaydi, TanimaSonucu

ZAMAN_FORMATI = "%Y-%m-%d %H:%M:%S"
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class YoklamaIslemSonucu:
    """Tek bir yoklama kaydı denemesinin sonucu."""

    islem: str  # 'kaydedildi', 'zaten_alindi', 'taninmadi'
    kisi_id: int | None
    ad_soyad: str | None
    durum: str | None
    gecikme_dakika: float | None
    kayit_id: int | None = None
    mesafe: float | None = None


@dataclass(frozen=True)
class KareYoklamaSonucu:
    """Bir karedeki tüm yüzlerin işlenmesi sonucu."""

    algilanan_yuz_sayisi: int
    sonuclar: list[YoklamaIslemSonucu]


def _zaman_ayristir(zaman: datetime | str) -> datetime:
    if isinstance(zaman, datetime):
        return zaman
    return datetime.fromisoformat(zaman)


def gecikme_ve_durum_hesapla(
    oturum_baslangic: datetime | str,
    yoklama_zamani: datetime | str,
    kurallar: YoklamaKuralAyarlari,
) -> tuple[float, str]:
    """Oturum başlangıcına göre gecikme dakikasını ve yoklama durumunu hesaplar."""
    baslangic = _zaman_ayristir(oturum_baslangic)
    yoklama = _zaman_ayristir(yoklama_zamani)

    fark_dakika = max(0.0, (yoklama - baslangic).total_seconds() / 60.0)
    gecikme = round(fark_dakika, 2)

    if gecikme <= kurallar.tolerans_dakika:
        durum = "geldi"
    elif gecikme <= kurallar.devamsizlik_siniri_dakika:
        durum = "gec"
    else:
        durum = "gelmedi"

    return gecikme, durum


def gonullu_kaydet(
    conn: sqlite3.Connection,
    ogrenci_no: str,
    ad_soyad: str,
    riza_onayi: bool,
    yuz_vektoru: list[float] | None = None,
    riza_tarihi: str | None = None,
) -> int:
    """Rıza onaylı gönüllüyü veritabanına ekler. Rıza yoksa reddeder."""
    if not riza_onayi:
        raise ValueError("Kişisel veri rızası vermeyen kişi sisteme kaydedilemez.")

    tarih_str = riza_tarihi or datetime.now().strftime(ZAMAN_FORMATI)
    vektor_json = json.dumps(yuz_vektoru) if yuz_vektoru is not None else None

    with conn:
        imlec = conn.execute(
            """
            INSERT INTO kisiler (ogrenci_no, ad_soyad, riza_onayi, riza_tarihi, yuz_vektoru)
            VALUES (?, ?, 1, ?, ?)
            """,
            (ogrenci_no.strip(), ad_soyad.strip(), tarih_str, vektor_json),
        )
    return int(imlec.lastrowid)


def oturum_ac(
    conn: sqlite3.Connection,
    ders_kodu: str,
    oturum_adi: str,
    baslangic_zamani: datetime | str | None = None,
    olusturan_kullanici_id: int | None = None,
) -> int:
    """Yeni bir açık ders oturumu başlatır."""
    baslangic_str = (
        _zaman_ayristir(baslangic_zamani).strftime(ZAMAN_FORMATI)
        if baslangic_zamani is not None
        else datetime.now().strftime(ZAMAN_FORMATI)
    )
    with conn:
        imlec = conn.execute(
            """
            INSERT INTO ders_oturumlari (
                ders_kodu, oturum_adi, baslangic_zamani, durum, olusturan_kullanici_id
            )
            VALUES (?, ?, ?, 'acik', ?)
            """,
            (ders_kodu.strip(), oturum_adi.strip(), baslangic_str, olusturan_kullanici_id),
        )
    return int(imlec.lastrowid)


def yoklama_kaydet(
    conn: sqlite3.Connection,
    ders_oturumu_id: int,
    kisi_id: int,
    yoklama_zamani: datetime | str,
    kurallar: YoklamaKuralAyarlari,
    tanima_mesafesi: float | None = None,
    kaynak: str = "kamera",
) -> YoklamaIslemSonucu:
    """Veritabanı UNIQUE kısıtını kullanarak çift kayıt engelini zorlar."""
    oturum = conn.execute(
        "SELECT id, baslangic_zamani, durum FROM ders_oturumlari WHERE id = ?",
        (ders_oturumu_id,),
    ).fetchone()
    if oturum is None:
        raise ValueError(f"Ders oturumu bulunamadı: {ders_oturumu_id}")
    if oturum["durum"] != "acik":
        raise ValueError(f"Kapalı oturuma yoklama alınamaz: {ders_oturumu_id}")

    kisi = conn.execute(
        "SELECT id, ad_soyad FROM kisiler WHERE id = ? AND aktif = 1",
        (kisi_id,),
    ).fetchone()
    if kisi is None:
        raise ValueError(f"Aktif gönüllü bulunamadı: {kisi_id}")

    yoklama_dt = _zaman_ayristir(yoklama_zamani)
    gecikme, durum = gecikme_ve_durum_hesapla(
        oturum["baslangic_zamani"], yoklama_dt, kurallar
    )
    yoklama_str = yoklama_dt.strftime(ZAMAN_FORMATI)

    try:
        with conn:
            imlec = conn.execute(
                """
                INSERT INTO yoklama_kayitlari (
                    ders_oturumu_id, kisi_id, yoklama_zamani,
                    gecikme_dakika, durum, tanima_mesafesi, kaynak
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ders_oturumu_id,
                    kisi_id,
                    yoklama_str,
                    gecikme,
                    durum,
                    tanima_mesafesi,
                    kaynak,
                ),
            )
        return YoklamaIslemSonucu(
            islem="kaydedildi",
            kisi_id=kisi_id,
            ad_soyad=str(kisi["ad_soyad"]),
            durum=durum,
            gecikme_dakika=gecikme,
            kayit_id=int(imlec.lastrowid),
            mesafe=tanima_mesafesi,
        )
    except sqlite3.IntegrityError:
        mevcut = conn.execute(
            """
            SELECT id, durum, gecikme_dakika
            FROM yoklama_kayitlari
            WHERE ders_oturumu_id = ? AND kisi_id = ?
            """,
            (ders_oturumu_id, kisi_id),
        ).fetchone()
        return YoklamaIslemSonucu(
            islem="zaten_alindi",
            kisi_id=kisi_id,
            ad_soyad=str(kisi["ad_soyad"]),
            durum=str(mevcut["durum"]) if mevcut else durum,
            gecikme_dakika=float(mevcut["gecikme_dakika"]) if mevcut else gecikme,
            kayit_id=int(mevcut["id"]) if mevcut else None,
            mesafe=tanima_mesafesi,
        )


def sinif_olustur(conn: sqlite3.Connection, kod: str, ad: str) -> int:
    """Yeni bir ders sınıfı (ör. BM202) oluşturur."""
    kod_temiz = kod.strip().upper()
    ad_temiz = ad.strip()
    if not kod_temiz or not ad_temiz:
        raise ValueError("Sınıf kodu ve adı zorunludur.")
    with conn:
        imlec = conn.execute(
            "INSERT INTO siniflar (kod, ad) VALUES (?, ?)",
            (kod_temiz, ad_temiz),
        )
    return int(imlec.lastrowid)


def kisi_siniflarini_guncelle(
    conn: sqlite3.Connection,
    kisi_id: int,
    sinif_ids: list[int],
) -> None:
    """Bir gönüllünün kayıtlı olduğu sınıfları (1 veya daha fazla) günceller."""
    benzersiz_ids = sorted({int(sid) for sid in sinif_ids})
    with conn:
        conn.execute("DELETE FROM kisi_sinif WHERE kisi_id = ?", (kisi_id,))
        for sid in benzersiz_ids:
            conn.execute(
                "INSERT INTO kisi_sinif (kisi_id, sinif_id) VALUES (?, ?)",
                (kisi_id, sid),
            )


def oturumu_kapat(
    conn: sqlite3.Connection,
    ders_oturumu_id: int,
    bitis_zamani: datetime | str | None = None,
    sinif_id: int | None = None,
) -> int:
    """Oturumu kapatır ve yoklaması olmayan kişileri 'gelmedi' olarak işler.

    sinif_id verilirse yalnızca o sınıfa kayıtlı aktif gönüllülerle karşılaştırır.
    """
    oturum = conn.execute(
        "SELECT id, durum FROM ders_oturumlari WHERE id = ?",
        (ders_oturumu_id,),
    ).fetchone()
    if oturum is None:
        raise ValueError(f"Ders oturumu bulunamadı: {ders_oturumu_id}")
    if oturum["durum"] == "kapali":
        return 0

    bitis_str = (
        _zaman_ayristir(bitis_zamani).strftime(ZAMAN_FORMATI)
        if bitis_zamani is not None
        else datetime.now().strftime(ZAMAN_FORMATI)
    )

    if sinif_id is not None:
        eksik_kisiler = conn.execute(
            """
            SELECT k.id
            FROM kisiler k
            JOIN kisi_sinif ks ON ks.kisi_id = k.id
            WHERE k.aktif = 1
              AND ks.sinif_id = ?
              AND NOT EXISTS (
                  SELECT 1 FROM yoklama_kayitlari y
                  WHERE y.ders_oturumu_id = ? AND y.kisi_id = k.id
              )
            """,
            (sinif_id, ders_oturumu_id),
        ).fetchall()
    else:
        eksik_kisiler = conn.execute(
            """
            SELECT k.id
            FROM kisiler k
            WHERE k.aktif = 1
              AND NOT EXISTS (
                  SELECT 1 FROM yoklama_kayitlari y
                  WHERE y.ders_oturumu_id = ? AND y.kisi_id = k.id
              )
            """,
            (ders_oturumu_id,),
        ).fetchall()

    with conn:
        for satir in eksik_kisiler:
            conn.execute(
                """
                INSERT INTO yoklama_kayitlari (
                    ders_oturumu_id, kisi_id, yoklama_zamani,
                    gecikme_dakika, durum, kaynak
                )
                VALUES (?, ?, ?, 0.0, 'gelmedi', 'manuel')
                """,
                (ders_oturumu_id, int(satir["id"]), bitis_str),
            )
        conn.execute(
            "UPDATE ders_oturumlari SET durum = 'kapali', bitis_zamani = ? WHERE id = ?",
            (bitis_str, ders_oturumu_id),
        )

    return len(eksik_kisiler)


def yoklama_duzelt(
    conn: sqlite3.Connection,
    yoklama_kaydi_id: int,
    degistiren_kullanici: str,
    yeni_durum: str,
    gerekce: str,
    yeni_kisi_id: int | None = None,
) -> int:
    """Yoklama kaydını düzeltir ve düzeltme defterine gerekçeli kayıt düşer."""
    if len(gerekce.strip()) < 5:
        raise ValueError("Düzeltme gerekçesi en az 5 karakter olmalıdır.")
    if yeni_durum not in ("geldi", "gec", "gelmedi"):
        raise ValueError(f"Geçersiz yoklama durumu: {yeni_durum}")

    kayit = conn.execute(
        "SELECT id, kisi_id, durum FROM yoklama_kayitlari WHERE id = ?",
        (yoklama_kaydi_id,),
    ).fetchone()
    if kayit is None:
        raise ValueError(f"Yoklama kaydı bulunamadı: {yoklama_kaydi_id}")

    eski_kisi_id = int(kayit["kisi_id"])
    eski_durum = str(kayit["durum"])
    hedef_kisi_id = yeni_kisi_id if yeni_kisi_id is not None else eski_kisi_id

    with conn:
        conn.execute(
            """
            UPDATE yoklama_kayitlari
            SET durum = ?, kisi_id = ?, kaynak = 'duzeltme'
            WHERE id = ?
            """,
            (yeni_durum, hedef_kisi_id, yoklama_kaydi_id),
        )
        imlec = conn.execute(
            """
            INSERT INTO duzeltme_defteri (
                yoklama_kaydi_id, degistiren_kullanici,
                eski_durum, yeni_durum, eski_kisi_id, yeni_kisi_id, gerekce
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                yoklama_kaydi_id,
                degistiren_kullanici.strip(),
                eski_durum,
                yeni_durum,
                eski_kisi_id,
                hedef_kisi_id,
                gerekce.strip(),
            ),
        )
    return int(imlec.lastrowid)


def aktif_galeriyi_yukle(conn: sqlite3.Connection) -> list[GaleriKaydi]:
    """Yüz vektörü tanımlı aktif gönüllüleri galeri listesi olarak döndürür."""
    satirlar = conn.execute(
        """
        SELECT id, ad_soyad, yuz_vektoru
        FROM kisiler
        WHERE aktif = 1 AND riza_onayi = 1 AND yuz_vektoru IS NOT NULL
        """
    ).fetchall()
    galeri: list[GaleriKaydi] = []
    for s in satirlar:
        vektor = json.loads(s["yuz_vektoru"])
        galeri.append(
            GaleriKaydi(
                kisi_id=int(s["id"]),
                ad_soyad=str(s["ad_soyad"]),
                vektor=[float(x) for x in vektor],
            )
        )
    return galeri


class YoklamaServisi:
    """Tanıyıcı katmanını ve iş kurallarını birleştiren uygulama servisi."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        ayarlar: UygulamaAyarlari,
        recognizer: BaseRecognizer,
    ) -> None:
        self.conn = conn
        self.ayarlar = ayarlar
        self.recognizer = recognizer

    def kareden_yoklama_al(
        self,
        ders_oturumu_id: int,
        kare: Any,
        yoklama_zamani: datetime | str | None = None,
        kaynak: str = "kamera",
    ) -> KareYoklamaSonucu:
        """Karedeki tüm yüzleri tanır ve her biri için kurallı yoklama uygular."""
        galeri = aktif_galeriyi_yukle(self.conn)
        tanima_sonuclari: list[TanimaSonucu] = self.recognizer.karedeki_yuzleri_tani(
            kare=kare,
            galeri=galeri,
            esik_mesafe=self.ayarlar.tanima.esik_mesafe,
        )

        zaman = yoklama_zamani if yoklama_zamani is not None else datetime.now()
        islem_sonuclari: list[YoklamaIslemSonucu] = []

        for sonuc in tanima_sonuclari:
            if sonuc.kalite_dusuk:
                logger.warning(
                    "kalite_dusuk: Oturum %s içinde yüz boyutu çok küçük (konum=%s).",
                    ders_oturumu_id,
                    sonuc.konum,
                )
                islem_sonuclari.append(
                    YoklamaIslemSonucu(
                        islem="kalite_dusuk",
                        kisi_id=None,
                        ad_soyad=None,
                        durum=None,
                        gecikme_dakika=None,
                        mesafe=sonuc.mesafe,
                    )
                )
                continue

            if not sonuc.tanindi or sonuc.kisi_id is None:
                islem_sonuclari.append(
                    YoklamaIslemSonucu(
                        islem="taninmadi",
                        kisi_id=None,
                        ad_soyad=None,
                        durum=None,
                        gecikme_dakika=None,
                        mesafe=sonuc.mesafe,
                    )
                )
                continue

            kayit_sonucu = yoklama_kaydet(
                conn=self.conn,
                ders_oturumu_id=ders_oturumu_id,
                kisi_id=sonuc.kisi_id,
                yoklama_zamani=zaman,
                kurallar=self.ayarlar.yoklama_kurallari,
                tanima_mesafesi=sonuc.mesafe,
                kaynak=kaynak,
            )
            islem_sonuclari.append(kayit_sonucu)

        return KareYoklamaSonucu(
            algilanan_yuz_sayisi=len(tanima_sonuclari),
            sonuclar=islem_sonuclari,
        )
