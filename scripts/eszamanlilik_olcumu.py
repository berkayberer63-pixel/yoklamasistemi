"""10 kez okutma ve 2 iş parçacığı (thread) eşzamanlılık çift kayıt engeli ölçüm betiği."""

from __future__ import annotations

import tempfile
import threading
from pathlib import Path

from src.config import ayarlari_yukle
from src.db import baglanti_ac
from src.migrate import migrationlari_uygula
from src.recognizer import FakeRecognizer
from src.rules import YoklamaServisi, gonullu_kaydet, oturum_ac, yoklama_kaydet


def on_kez_okutma_olcumu() -> dict[str, int]:
    """Aynı kişiyi aynı oturumda 10 kez okutur ve SQL satır sayısını doğrular."""
    ayarlar = ayarlari_yukle()
    with tempfile.TemporaryDirectory() as gecici:
        db_yolu = Path(gecici) / "on_kez.db"
        migrationlari_uygula(db_yolu=db_yolu)
        conn = baglanti_ac(db_yolu)
        try:
            kisi_id = gonullu_kaydet(conn, "2026950", "On Kez Test", True, [0.1, 0.2, 0.3])
            oturum_id = oturum_ac(conn, "BM222", "10x Olcum", "2026-12-03 09:00:00")
            servis = YoklamaServisi(conn, ayarlar, FakeRecognizer())

            islemler = []
            for dk in range(10):
                sonuc = servis.kareden_yoklama_al(
                    oturum_id,
                    [[0.1, 0.2, 0.3]],
                    f"2026-12-03 09:{dk:02d}:00",
                )
                islemler.append(sonuc.sonuclar[0].islem)

            sql_satir_sayisi = conn.execute(
                "SELECT COUNT(*) FROM yoklama_kayitlari WHERE ders_oturumu_id = ? AND kisi_id = ?",
                (oturum_id, kisi_id),
            ).fetchone()[0]

            return {
                "deneme_sayisi": 10,
                "kaydedildi": islemler.count("kaydedildi"),
                "zaten_alindi": islemler.count("zaten_alindi"),
                "sql_satir_sayisi": int(sql_satir_sayisi),
            }
        finally:
            conn.close()


def eszamanli_thread_olcumu() -> dict[str, int]:
    """İki iş parçacığından aynı anda yoklama_kaydet çağırarak DB UNIQUE kısıtını doğrular."""
    ayarlar = ayarlari_yukle()
    with tempfile.TemporaryDirectory() as gecici:
        db_yolu = Path(gecici) / "thread_test.db"
        migrationlari_uygula(db_yolu=db_yolu)

        kurulum_conn = baglanti_ac(db_yolu)
        try:
            kisi_id = gonullu_kaydet(kurulum_conn, "2026951", "Thread Test", True)
            oturum_id = oturum_ac(kurulum_conn, "BM222", "Thread Olcum", "2026-12-03 09:00:00")
        finally:
            kurulum_conn.close()

        bariyer = threading.Barrier(2)
        sonuclar: list[str] = []
        kilit = threading.Lock()

        def isci():
            conn = baglanti_ac(db_yolu)
            conn.execute("PRAGMA busy_timeout = 5000;")
            try:
                bariyer.wait()
                res = yoklama_kaydet(
                    conn,
                    oturum_id,
                    kisi_id,
                    "2026-12-03 09:04:00",
                    ayarlar.yoklama_kurallari,
                )
                with kilit:
                    sonuclar.append(res.islem)
            finally:
                conn.close()

        t1 = threading.Thread(target=isci)
        t2 = threading.Thread(target=isci)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        kontrol_conn = baglanti_ac(db_yolu)
        try:
            sql_satir_sayisi = kontrol_conn.execute(
                "SELECT COUNT(*) FROM yoklama_kayitlari WHERE ders_oturumu_id = ? AND kisi_id = ?",
                (oturum_id, kisi_id),
            ).fetchone()[0]
        finally:
            kontrol_conn.close()

        return {
            "thread_sayisi": 2,
            "kaydedildi": sonuclar.count("kaydedildi"),
            "zaten_alindi": sonuclar.count("zaten_alindi"),
            "sql_satir_sayisi": int(sql_satir_sayisi),
        }


def main() -> None:
    on_kez = on_kez_okutma_olcumu()
    thread_sonuc = eszamanli_thread_olcumu()

    rapor = (
        "# Çift Kayıt Engeli ve Eşzamanlılık Ölçüm Sonucu\n\n"
        "## 1. Aynı Kişi 10 Kez Okutma Ölçümü\n"
        f"- Toplam okutma: {on_kez['deneme_sayisi']}\n"
        f"- Kaydedildi: {on_kez['kaydedildi']}\n"
        f"- Zaten alındı (UNIQUE engeli): {on_kez['zaten_alindi']}\n"
        f"- SQL `COUNT(*)` sonucu: **{on_kez['sql_satir_sayisi']}**\n\n"
        "## 2. İki İş Parçacığı (Thread) Eşzamanlı INSERT Ölçümü\n"
        f"- Eşzamanlı thread: {thread_sonuc['thread_sayisi']}\n"
        f"- Kaydedildi: {thread_sonuc['kaydedildi']}\n"
        f"- Zaten alındı (UNIQUE engeli): {thread_sonuc['zaten_alindi']}\n"
        f"- SQL `COUNT(*)` sonucu: **{thread_sonuc['sql_satir_sayisi']}**\n"
    )
    Path("reports").mkdir(exist_ok=True)
    hedef = Path("reports/eszamanlilik_olcum_sonucu.md")
    hedef.write_text(rapor, encoding="utf-8")
    print(rapor)
    print(f"Kaydedildi: {hedef}")


if __name__ == "__main__":
    main()
