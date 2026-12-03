"""Mahremiyet araçları: yüz bulanıklaştırma ve isim maskeleme."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2

from src.recognizer import opencv_yuz_konumlari


def isim_maskele(ad_soyad: str) -> str:
    """Rapor ve ekran görüntülerinde isimleri maskeler (ör. 'Ali Veli' -> 'A*** V***')."""
    parcalar = ad_soyad.strip().split()
    if not parcalar:
        return ""
    return " ".join(f"{p[0]}***" for p in parcalar if p)


def yuzleri_bulaniklastir(
    goruntu: Any,
    konumlar: list[tuple[int, int, int, int]] | None = None,
    cekirdek_boyutu: int = 51,
) -> Any:
    """Görüntüdeki yüz bölgelerini Gaussian bulanıklaştırma ile gizler."""
    kopya = goruntu.copy()
    hedef_konumlar = konumlar if konumlar is not None else opencv_yuz_konumlari(kopya)

    ksize = cekirdek_boyutu if cekirdek_boyutu % 2 == 1 else cekirdek_boyutu + 1
    yukseklik, genislik = kopya.shape[:2]

    for top, right, bottom, left in hedef_konumlar:
        y1 = max(0, top)
        y2 = min(yukseklik, bottom)
        x1 = max(0, left)
        x2 = min(genislik, right)
        if y2 > y1 and x2 > x1:
            bolge = kopya[y1:y2, x1:x2]
            kopya[y1:y2, x1:x2] = cv2.GaussianBlur(bolge, (ksize, ksize), 30)

    return kopya


def goruntuyu_anonimlestir(
    giris_yolu: str | Path,
    cikis_yolu: str | Path,
    konumlar: list[tuple[int, int, int, int]] | None = None,
) -> tuple[Path, int]:
    """Görsel dosyasındaki yüzleri bulanıklaştırıp yeni dosyaya kaydeder."""
    goruntu = cv2.imread(str(giris_yolu))
    if goruntu is None:
        raise ValueError(f"Görüntü okunamadı: {giris_yolu}")

    hedef_konumlar = konumlar if konumlar is not None else opencv_yuz_konumlari(goruntu)
    anonim = yuzleri_bulaniklastir(goruntu, konumlar=hedef_konumlar)

    cikis = Path(cikis_yolu)
    cikis.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(cikis), anonim)
    return cikis, len(hedef_konumlar)
