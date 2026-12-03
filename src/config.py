"""Yapılandırma yükleme ve doğrulama modülü."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

VARSAYILAN_CONFIG_YOLU = Path(__file__).resolve().parent.parent / "config.json"


@dataclass(frozen=True)
class YoklamaKuralAyarlari:
    """Yoklama geç kalma ve devamsızlık eşik ayarları."""

    tolerans_dakika: int
    devamsizlik_siniri_dakika: int


@dataclass(frozen=True)
class TanimaAyarlari:
    """Yüz tanıma ve kamera ayarları."""

    esik_mesafe: float
    algilama_modeli: str
    kamera_indeksi: int


@dataclass(frozen=True)
class DepolamaAyarlari:
    """Veritabanı, rapor ve yüz verisi klasör yolları."""

    veritabani_yolu: str
    rapor_klasoru: str
    yuz_verisi_klasoru: str


@dataclass(frozen=True)
class MahremiyetAyarlari:
    """Kişisel veri ve rıza ayarları."""

    riza_zorunlu: bool
    raporda_bulaniklastir: bool


@dataclass(frozen=True)
class UygulamaAyarlari:
    """Tüm uygulama yapılandırmasını tutan kök sınıf."""

    yoklama_kurallari: YoklamaKuralAyarlari
    tanima: TanimaAyarlari
    depolama: DepolamaAyarlari
    mahremiyet: MahremiyetAyarlari


def ayarlari_yukle(yol: str | Path | None = None) -> UygulamaAyarlari:
    """JSON yapılandırma dosyasını okur, doğrular ve dataclass olarak döndürür."""
    hedef_yol = Path(yol) if yol is not None else VARSAYILAN_CONFIG_YOLU
    with hedef_yol.open("r", encoding="utf-8") as f:
        veri = json.load(f)

    kurallar_ham = veri["yoklama_kurallari"]
    tolerans = int(kurallar_ham["tolerans_dakika"])
    devamsizlik_siniri = int(kurallar_ham["devamsizlik_siniri_dakika"])

    if tolerans < 0:
        raise ValueError("tolerans_dakika 0 veya daha büyük olmalıdır.")
    if devamsizlik_siniri < tolerans:
        raise ValueError(
            "devamsizlik_siniri_dakika, tolerans_dakika değerinden küçük olamaz."
        )

    tanima_ham = veri["tanima"]
    esik_mesafe = float(tanima_ham["esik_mesafe"])
    if not (0.0 < esik_mesafe <= 1.0):
        raise ValueError("esik_mesafe (0.0, 1.0] aralığında olmalıdır.")

    depolama_ham = veri["depolama"]
    mahremiyet_ham = veri["mahremiyet"]

    return UygulamaAyarlari(
        yoklama_kurallari=YoklamaKuralAyarlari(
            tolerans_dakika=tolerans,
            devamsizlik_siniri_dakika=devamsizlik_siniri,
        ),
        tanima=TanimaAyarlari(
            esik_mesafe=esik_mesafe,
            algilama_modeli=str(tanima_ham["algilama_modeli"]),
            kamera_indeksi=int(tanima_ham["kamera_indeksi"]),
        ),
        depolama=DepolamaAyarlari(
            veritabani_yolu=str(depolama_ham["veritabani_yolu"]),
            rapor_klasoru=str(depolama_ham["rapor_klasoru"]),
            yuz_verisi_klasoru=str(depolama_ham["yuz_verisi_klasoru"]),
        ),
        mahremiyet=MahremiyetAyarlari(
            riza_zorunlu=bool(mahremiyet_ham["riza_zorunlu"]),
            raporda_bulaniklastir=bool(mahremiyet_ham["raporda_bulaniklastir"]),
        ),
    )
