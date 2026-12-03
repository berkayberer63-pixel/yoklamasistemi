"""Galeri büyüklüğüne (10, 20, 30) ve eşiklere göre 100 deneme karesiyle yanlış tanıma ölçümü."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.recognizer import FakeRecognizer, GaleriKaydi


def _birim_vektor_uret(rng: np.random.Generator, boyut: int = 128) -> np.ndarray:
    v = rng.normal(0.0, 1.0, size=boyut)
    norm = float(np.linalg.norm(v))
    return v / (norm if norm > 0 else 1.0)


def olcum_calistir(
    galeri_boyutlari: tuple[int, ...] = (10, 20, 30),
    esikler: tuple[float, ...] = (0.45, 0.50, 0.55, 0.60, 0.65),
    deneme_sayisi: int = 100,
    seed: int = 42,
) -> pd.DataFrame:
    """Her galeri büyüklüğü için 100 deneme karesi üzerinden yanlış eşleşme ve doğruluğu ölçer."""
    rng = np.random.default_rng(seed)
    tanıyıcı = FakeRecognizer()
    satirlar: list[dict[str, object]] = []

    for galeri_boyutu in galeri_boyutlari:
        merkezler = [_birim_vektor_uret(rng) for _ in range(galeri_boyutu)]
        galeri = [
            GaleriKaydi(kisi_id=i + 1, ad_soyad=f"Kisi_{i + 1}", vektor=merkezler[i].tolist())
            for i in range(galeri_boyutu)
        ]

        # Sabit 100 gerçek deneme karesi
        gercek_ornekler: list[tuple[int, list[float]]] = []
        for i in range(deneme_sayisi):
            kisi_idx = i % galeri_boyutu
            gurultu = rng.normal(0.0, 0.045, size=128)
            ornek = (merkezler[kisi_idx] + gurultu).tolist()
            gercek_ornekler.append((kisi_idx + 1, ornek))

        # Sabit 100 yabancı (galeri dışı) deneme karesi
        yabanci_ornekler: list[list[float]] = []
        for k in range(deneme_sayisi):
            if k % 3 == 0:
                temel = merkezler[k % galeri_boyutu]
                yabanci = (temel + rng.normal(0.0, 0.055, size=128)).tolist()
            else:
                yabanci = _birim_vektor_uret(rng).tolist()
            yabanci_ornekler.append(yabanci)

        for esik in esikler:
            dogru_tanima = 0
            yanlis_ret = 0
            yanlis_kisiye_eslesme = 0
            yanlis_kabul = 0

            for gercek_id, vek in gercek_ornekler:
                sonuc = tanıyıcı.karedeki_yuzleri_tani([vek], galeri, esik)[0]
                if not sonuc.tanindi:
                    yanlis_ret += 1
                elif sonuc.kisi_id == gercek_id:
                    dogru_tanima += 1
                else:
                    yanlis_kisiye_eslesme += 1

            for vek in yabanci_ornekler:
                sonuc = tanıyıcı.karedeki_yuzleri_tani([vek], galeri, esik)[0]
                if sonuc.tanindi:
                    yanlis_kabul += 1

            toplam_deneme = len(gercek_ornekler) + len(yabanci_ornekler)
            dogru_karar = dogru_tanima + (len(yabanci_ornekler) - yanlis_kabul)

            satirlar.append(
                {
                    "galeri_boyutu": galeri_boyutu,
                    "esik_mesafe": esik,
                    "deneme_karesi": deneme_sayisi,
                    "dogru_tanima_orani_yuzde": round((dogru_tanima / deneme_sayisi) * 100.0, 2),
                    "yanlis_ret_orani_yuzde": round((yanlis_ret / deneme_sayisi) * 100.0, 2),
                    "yanlis_kisiye_yazilan_adet": yanlis_kisiye_eslesme,
                    "yanlis_kabul_orani_far_yuzde": round((yanlis_kabul / deneme_sayisi) * 100.0, 2),
                    "yoklama_dogrulugu_yuzde": round((dogru_karar / toplam_deneme) * 100.0, 2),
                }
            )

    return pd.DataFrame(satirlar)


def olcum_raporunu_kaydet(
    df: pd.DataFrame,
    rapor_klasoru: str | Path = "reports",
) -> tuple[Path, Path]:
    """Ölçüm tablosunu CSV ve Markdown olarak kaydeder."""
    klasor = Path(rapor_klasoru)
    klasor.mkdir(parents=True, exist_ok=True)

    csv_yolu = klasor / "yanlis_tanima_olcum_tablosu.csv"
    md_yolu = klasor / "yanlis_tanima_olcum_tablosu.md"

    df.to_csv(csv_yolu, index=False, encoding="utf-8-sig")
    md_yolu.write_text(
        "# Yanlış Tanıma Oranı ve Yoklama Doğruluğu Ölçüm Tablosu (10, 20, 30 Kişilik Galeri × 100 Deneme)\n\n"
        + df.to_string(index=False)
        + "\n",
        encoding="utf-8",
    )
    return csv_yolu, md_yolu


if __name__ == "__main__":
    tablo = olcum_calistir()
    csv_yol, md_yol = olcum_raporunu_kaydet(tablo)
    print(tablo.to_string(index=False))
    print(f"\nKaydedilen dosyalar: {csv_yol}, {md_yol}")
