"""Proje tesliminden sonra yerel kişisel verileri (SQLite DB ve yüz görselleri) temizleme betiği."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def yerel_veriyi_temizle(
    veri_klasoru: str | Path = "data",
    onay: bool = False,
) -> list[Path]:
    """data/*.db ve data/faces/* dosyalarını listeler; onay=True ise siler."""
    klasor = Path(veri_klasoru)
    hedefler: list[Path] = []

    if not klasor.exists():
        return hedefler

    hedefler.extend(sorted(klasor.glob("*.db")))
    yuz_klasoru = klasor / "faces"
    if yuz_klasoru.exists():
        hedefler.extend(sorted(p for p in yuz_klasoru.iterdir() if p.name != ".gitkeep"))

    if onay:
        for hedef in hedefler:
            if hedef.is_dir():
                shutil.rmtree(hedef)
            elif hedef.exists():
                hedef.unlink()

    return hedefler


def main() -> None:
    parser = argparse.ArgumentParser(description="Yerel kişisel veri temizleme aracı")
    parser.add_argument("--data-dir", default="data", help="Veri klasörü (varsayılan: data)")
    parser.add_argument(
        "--onay",
        action="store_true",
        help="Belirtilmezse yalnızca silinecek dosyaları listeler (dry-run).",
    )
    args = parser.parse_args()

    hedefler = yerel_veriyi_temizle(veri_klasoru=args.data_dir, onay=args.onay)
    if not hedefler:
        print("Temizlenecek kişisel veri dosyası bulunamadı.")
        return

    if args.onay:
        print("Silinen kişisel veri dosyaları:")
    else:
        print("Dry-run modu (--onay verilmedi). Silinecek dosyalar:")

    for h in hedefler:
        print(f" - {h}")


if __name__ == "__main__":
    main()
