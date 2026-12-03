"""Mahremiyet araçları, yanlış tanıma oranı ölçümü ve veri temizleme testleri."""

from __future__ import annotations

import numpy as np

from scripts.eszamanlilik_olcumu import eszamanli_thread_olcumu
from scripts.veri_temizle import yerel_veriyi_temizle
from scripts.yanlis_tanima_olcumu import olcum_calistir
from src.privacy import isim_maskele, yuzleri_bulaniklastir


def test_isim_maskeleme():
    assert isim_maskele("Ali Veli") == "A*** V***"
    assert isim_maskele("Zeynep") == "Z***"
    assert isim_maskele("") == ""


def test_yuz_bulaniklastirma_pikselleri_degistirir():
    goruntu = np.zeros((120, 120, 3), dtype=np.uint8)
    goruntu[20:80, 20:80] = 255
    goruntu[40:60, 40:60] = 0

    bulanik = yuzleri_bulaniklastir(goruntu, konumlar=[(20, 80, 80, 20)], cekirdek_boyutu=21)
    assert not np.array_equal(goruntu, bulanik)
    # Yüz dışındaki pikseller korunur
    assert np.array_equal(goruntu[0:10, 0:10], bulanik[0:10, 0:10])


def test_yanlis_tanima_olcumu_tablo_uretir():
    df = olcum_calistir(galeri_boyutlari=(10,), esikler=(0.45, 0.60))
    assert len(df) == 2
    assert set(df.columns) >= {
        "galeri_boyutu",
        "esik_mesafe",
        "dogru_tanima_orani_yuzde",
        "yanlis_ret_orani_yuzde",
        "yanlis_kabul_orani_far_yuzde",
        "yoklama_dogrulugu_yuzde",
    }


def test_veri_temizle_dry_run_ve_onayli_silme(tmp_path):
    db = tmp_path / "yoklama.db"
    db.write_text("test", encoding="utf-8")
    yuz_klasoru = tmp_path / "faces"
    yuz_klasoru.mkdir()
    foto = yuz_klasoru / "ornek.jpg"
    foto.write_text("img", encoding="utf-8")

    dry = yerel_veriyi_temizle(tmp_path, onay=False)
    assert len(dry) == 2
    assert db.exists() and foto.exists()

    silinen = yerel_veriyi_temizle(tmp_path, onay=True)
    assert len(silinen) == 2
    assert not db.exists() and not foto.exists()


def test_iki_thread_eszamanli_ekleme_tek_satir_yazar():
    sonuc = eszamanli_thread_olcumu()
    assert sonuc["kaydedildi"] == 1
    assert sonuc["zaten_alindi"] == 1
    assert sonuc["sql_satir_sayisi"] == 1


def test_galeri_20_kisi_100_denemede_yanlis_kisi_en_cok_2():
    df = olcum_calistir(galeri_boyutlari=(20,), esikler=(0.55,), deneme_sayisi=100)
    assert len(df) == 1
    assert int(df.loc[0, "yanlis_kisiye_yazilan_adet"]) <= 2
