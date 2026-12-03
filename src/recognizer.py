"""Tanıyıcı soyutlaması, OpenCV/face_recognition uyarlayıcısı ve sahte tanıyıcı."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MODEL_KLASORU = Path(__file__).resolve().parent.parent / "models"
YUNET_MODEL_YOLU = MODEL_KLASORU / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL_YOLU = MODEL_KLASORU / "face_recognition_sface_2021dec.onnx"
_YUNET_BYTES: bytes | None = None
_SFACE_BYTES: bytes | None = None
MIN_YUZ_BOYUT_PX = 40


@dataclass(frozen=True)
class GaleriKaydi:
    """Galerideki rızalı bir kişinin kimlik ve yüz vektörü bilgisi."""

    kisi_id: int
    ad_soyad: str
    vektor: list[float]


@dataclass(frozen=True)
class TanimaSonucu:
    """Tek bir algılanan yüz için 1:N kimliklendirme sonucu."""

    kisi_id: int | None
    ad_soyad: str | None
    mesafe: float | None
    konum: tuple[int, int, int, int] | None = None
    tanindi: bool = False
    kalite_dusuk: bool = False


def _yuz_kalitesi_yeterli_mi(konum: tuple[int, int, int, int]) -> bool:
    top, right, bottom, left = konum
    return (bottom - top) >= MIN_YUZ_BOYUT_PX and (right - left) >= MIN_YUZ_BOYUT_PX


class BaseRecognizer(ABC):
    """Yüz tanıma katmanı için soyut temel sınıf (BM 205)."""

    @abstractmethod
    def karedeki_yuzleri_tani(
        self,
        kare: Any,
        galeri: list[GaleriKaydi],
        esik_mesafe: float,
    ) -> list[TanimaSonucu]:
        """Karedeki tüm yüzleri algılar ve galeri ile 1:N karşılaştırır."""

    @abstractmethod
    def yuz_vektoru_cikar(self, goruntu: Any) -> list[float] | None:
        """Kayıt görüntüsünden tek bir yüz vektörü çıkarır."""


def _yunet_yuz_satirlari(kare: np.ndarray) -> np.ndarray | None:
    """YuNet (FaceDetectorYN) ile ham algılama matrisini döndürür."""
    global _YUNET_BYTES
    if not (YUNET_MODEL_YOLU.exists() and hasattr(cv2, "FaceDetectorYN")):
        return None
    h, w = kare.shape[:2]
    if h == 0 or w == 0:
        return None
    if _YUNET_BYTES is None:
        _YUNET_BYTES = YUNET_MODEL_YOLU.read_bytes()
    bgr = cv2.cvtColor(kare, cv2.COLOR_GRAY2BGR) if len(kare.shape) == 2 else kare
    algilayici = cv2.FaceDetectorYN.create("onnx", _YUNET_BYTES, b"", (w, h), 0.6, 0.3, 5000)
    _, yuzler = algilayici.detect(bgr)
    return yuzler


def opencv_yuz_konumlari(kare: Any) -> list[tuple[int, int, int, int]]:
    """OpenCV FaceDetectorYN (YuNet) ile karedeki tüm yüzlerin (top, right, bottom, left) kutularını döndürür."""
    if kare is None or not isinstance(kare, np.ndarray):
        return []

    yuzler = _yunet_yuz_satirlari(kare)
    if yuzler is not None:
        sonuclar: list[tuple[int, int, int, int]] = []
        for yuz in yuzler:
            x, y, w, h = int(yuz[0]), int(yuz[1]), int(yuz[2]), int(yuz[3])
            sonuclar.append((y, x + w, y + h, x))
        return sonuclar

    if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
        gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY) if len(kare.shape) == 3 else kare
        cascade_yolu = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        siniflandirici = cv2.CascadeClassifier(cascade_yolu)
        kutular = siniflandirici.detectMultiScale(
            gri, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
        )
        return [(int(y), int(x + w), int(y + h), int(x)) for x, y, w, h in kutular]

    return []


class FaceRecognitionAdapter(BaseRecognizer):
    """Gerçek face_recognition + OpenCV kütüphanelerini kullanan uyarlayıcı."""

    def __init__(self, algilama_modeli: str = "hog") -> None:
        self.algilama_modeli = algilama_modeli
        try:
            import face_recognition  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "face_recognition kütüphanesi kurulu değil. "
                "Kurulum için requirements-face.txt dosyasına bakın veya FakeRecognizer kullanın."
            ) from exc
        self._fr = face_recognition

    def yuz_vektoru_cikar(self, goruntu: Any) -> list[float] | None:
        rgb = cv2.cvtColor(goruntu, cv2.COLOR_BGR2RGB)
        konumlar = self._fr.face_locations(rgb, model=self.algilama_modeli)
        if not konumlar:
            return None
        vektorler = self._fr.face_encodings(rgb, known_face_locations=[konumlar[0]])
        if not vektorler:
            return None
        return [float(x) for x in vektorler[0]]

    def karedeki_yuzleri_tani(
        self,
        kare: Any,
        galeri: list[GaleriKaydi],
        esik_mesafe: float,
    ) -> list[TanimaSonucu]:
        rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
        konumlar = self._fr.face_locations(rgb, model=self.algilama_modeli)
        if not konumlar:
            return []

        vektorler = self._fr.face_encodings(rgb, known_face_locations=konumlar)
        sonuclar: list[TanimaSonucu] = []

        for konum, vektor in zip(konumlar, vektorler):
            kutu = (int(konum[0]), int(konum[1]), int(konum[2]), int(konum[3]))
            if not _yuz_kalitesi_yeterli_mi(kutu):
                sonuclar.append(
                    TanimaSonucu(
                        kisi_id=None,
                        ad_soyad=None,
                        mesafe=None,
                        konum=kutu,
                        tanindi=False,
                        kalite_dusuk=True,
                    )
                )
                continue
            en_yakin = _en_yakin_eslesme([float(x) for x in vektor], galeri, esik_mesafe)
            sonuclar.append(
                TanimaSonucu(
                    kisi_id=en_yakin.kisi_id,
                    ad_soyad=en_yakin.ad_soyad,
                    mesafe=en_yakin.mesafe,
                    konum=kutu,
                    tanindi=en_yakin.tanindi,
                )
            )
        return sonuclar


class OpenCVRecognizer(BaseRecognizer):
    """dlib/C++ derleyicisi gerektirmeyen OpenCV YuNet + SFace tabanlı 1:N yüz tanıyıcı."""

    def __init__(self) -> None:
        global _SFACE_BYTES
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        if SFACE_MODEL_YOLU.exists() and hasattr(cv2, "FaceRecognizerSF"):
            if _SFACE_BYTES is None:
                _SFACE_BYTES = SFACE_MODEL_YOLU.read_bytes()
            self._sface = cv2.FaceRecognizerSF.create("onnx", _SFACE_BYTES, b"")
        else:
            self._sface = None

    def _sface_vektoru_cikar(self, kare: np.ndarray, yuz_satiri: np.ndarray) -> list[float]:
        """SFace ile 128-B derin öğrenme yüz vektörü çıkarır ve eşik 0.55 ile uyumlu ölçekler."""
        assert self._sface is not None
        bgr = cv2.cvtColor(kare, cv2.COLOR_GRAY2BGR) if len(kare.shape) == 2 else kare
        hizalanmis = self._sface.alignCrop(bgr, yuz_satiri)
        ozellik = self._sface.feature(hizalanmis).flatten().astype(np.float32)
        norm = float(np.linalg.norm(ozellik))
        if norm > 0:
            ozellik = (ozellik / norm) * 0.5
        return [round(float(x), 6) for x in ozellik]

    def _yuzden_vektor_cikar(
        self, goruntu: np.ndarray, konum: tuple[int, int, int, int]
    ) -> list[float]:
        top, right, bottom, left = konum
        h, w = goruntu.shape[:2]
        y1, y2 = max(0, top), min(h, bottom)
        x1, x2 = max(0, left), min(w, right)
        kirpilmis = goruntu[y1:y2, x1:x2]
        gri = (
            cv2.cvtColor(kirpilmis, cv2.COLOR_BGR2GRAY)
            if len(kirpilmis.shape) == 3
            else kirpilmis
        )
        gri = self._clahe.apply(cv2.resize(gri, (32, 32)))

        # 64 boyutlu ortalama yoğunluk (8x8 bloklar)
        yogunluk = cv2.resize(gri, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()

        # 32 boyutlu Sobel gradyan büyüklüğü (8x4 bloklar)
        gx = cv2.Sobel(gri, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gri, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx**2 + gy**2)
        gradyan = cv2.resize(mag, (8, 4), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()

        # 16 boyutlu 4x4 yerel standart sapma
        varyans_list: list[float] = []
        for r in range(0, 32, 8):
            for c in range(0, 32, 8):
                varyans_list.append(float(np.std(gri[r : r + 8, c : c + 8])))
        varyans = np.array(varyans_list, dtype=np.float32)

        # 16 boyutlu yoğunluk histogramı
        hist = cv2.calcHist([gri], [0], None, [16], [0, 256]).astype(np.float32).flatten()

        vektor = np.concatenate([yogunluk / 255.0, gradyan / 255.0, varyans / 128.0, hist / 1024.0])
        norm = float(np.linalg.norm(vektor))
        if norm > 0:
            vektor = vektor / norm
        return [round(float(x), 6) for x in vektor]

    def yuz_vektoru_cikar(self, goruntu: Any) -> list[float] | None:
        if isinstance(goruntu, list):
            return [float(x) for x in goruntu]
        if goruntu is None or not isinstance(goruntu, np.ndarray):
            return None

        if self._sface is not None:
            yuz_satirlari = _yunet_yuz_satirlari(goruntu)
            if yuz_satirlari is not None and len(yuz_satirlari) > 0:
                return self._sface_vektoru_cikar(goruntu, yuz_satirlari[0])

        konumlar = opencv_yuz_konumlari(goruntu)
        if not konumlar:
            return None
        return self._yuzden_vektor_cikar(goruntu, konumlar[0])

    def karedeki_yuzleri_tani(
        self,
        kare: Any,
        galeri: list[GaleriKaydi],
        esik_mesafe: float,
    ) -> list[TanimaSonucu]:
        if isinstance(kare, list):
            sonuclar: list[TanimaSonucu] = []
            for idx, ham_vektor in enumerate(kare):
                vektor = [float(x) for x in ham_vektor]
                eslesme = _en_yakin_eslesme(vektor, galeri, esik_mesafe)
                sonuclar.append(
                    TanimaSonucu(
                        kisi_id=eslesme.kisi_id,
                        ad_soyad=eslesme.ad_soyad,
                        mesafe=eslesme.mesafe,
                        konum=(0, (idx + 1) * 100, 100, idx * 100),
                        tanindi=eslesme.tanindi,
                    )
                )
            return sonuclar

        if kare is None or not isinstance(kare, np.ndarray):
            return []

        if self._sface is not None:
            yuz_satirlari = _yunet_yuz_satirlari(kare)
            if yuz_satirlari is not None:
                sonuclar = []
                for yuz in yuz_satirlari:
                    x, y, w, h = int(yuz[0]), int(yuz[1]), int(yuz[2]), int(yuz[3])
                    kutu = (y, x + w, y + h, x)
                    if not _yuz_kalitesi_yeterli_mi(kutu):
                        sonuclar.append(
                            TanimaSonucu(
                                kisi_id=None,
                                ad_soyad=None,
                                mesafe=None,
                                konum=kutu,
                                tanindi=False,
                                kalite_dusuk=True,
                            )
                        )
                        continue
                    vektor = self._sface_vektoru_cikar(kare, yuz)
                    eslesme = _en_yakin_eslesme(vektor, galeri, esik_mesafe)
                    sonuclar.append(
                        TanimaSonucu(
                            kisi_id=eslesme.kisi_id,
                            ad_soyad=eslesme.ad_soyad,
                            mesafe=eslesme.mesafe,
                            konum=kutu,
                            tanindi=eslesme.tanindi,
                        )
                    )
                return sonuclar

        konumlar = opencv_yuz_konumlari(kare)
        sonuclar = []
        for konum in konumlar:
            if not _yuz_kalitesi_yeterli_mi(konum):
                sonuclar.append(
                    TanimaSonucu(
                        kisi_id=None,
                        ad_soyad=None,
                        mesafe=None,
                        konum=konum,
                        tanindi=False,
                        kalite_dusuk=True,
                    )
                )
                continue
            vektor = self._yuzden_vektor_cikar(kare, konum)
            eslesme = _en_yakin_eslesme(vektor, galeri, esik_mesafe)
            sonuclar.append(
                TanimaSonucu(
                    kisi_id=eslesme.kisi_id,
                    ad_soyad=eslesme.ad_soyad,
                    mesafe=eslesme.mesafe,
                    konum=konum,
                    tanindi=eslesme.tanindi,
                )
            )
        return sonuclar


class FakeRecognizer(BaseRecognizer):
    """Testler ve kamerasız demo için deterministik sahte yüz tanıyıcı."""

    def __init__(self, sabit_sonuclar: list[TanimaSonucu] | None = None) -> None:
        self.sabit_sonuclar = sabit_sonuclar

    def yuz_vektoru_cikar(self, goruntu: Any) -> list[float] | None:
        if isinstance(goruntu, list):
            return [float(x) for x in goruntu]
        return None

    def karedeki_yuzleri_tani(
        self,
        kare: Any,
        galeri: list[GaleriKaydi],
        esik_mesafe: float,
    ) -> list[TanimaSonucu]:
        if self.sabit_sonuclar is not None:
            filtrelenmis: list[TanimaSonucu] = []
            for s in self.sabit_sonuclar:
                if s.tanindi and s.mesafe is not None and s.mesafe <= esik_mesafe:
                    filtrelenmis.append(s)
                else:
                    filtrelenmis.append(
                        TanimaSonucu(
                            kisi_id=None,
                            ad_soyad=None,
                            mesafe=s.mesafe,
                            konum=s.konum,
                            tanindi=False,
                            kalite_dusuk=s.kalite_dusuk,
                        )
                    )
            return filtrelenmis

        if not isinstance(kare, list):
            return []

        sonuclar: list[TanimaSonucu] = []
        for idx, ham_vektor in enumerate(kare):
            vektor = [float(x) for x in ham_vektor]
            eslesme = _en_yakin_eslesme(vektor, galeri, esik_mesafe)
            sonuclar.append(
                TanimaSonucu(
                    kisi_id=eslesme.kisi_id,
                    ad_soyad=eslesme.ad_soyad,
                    mesafe=eslesme.mesafe,
                    konum=(0, (idx + 1) * 100, 100, idx * 100),
                    tanindi=eslesme.tanindi,
                )
            )
        return sonuclar


def _en_yakin_eslesme(
    hedef_vektor: list[float],
    galeri: list[GaleriKaydi],
    esik_mesafe: float,
) -> TanimaSonucu:
    """1:N kimliklendirme: galerideki en yakın kişiyi Öklid mesafesiyle bulur."""
    if not galeri:
        return TanimaSonucu(kisi_id=None, ad_soyad=None, mesafe=None, tanindi=False)

    en_iyi_kayit: GaleriKaydi | None = None
    en_kucuk_mesafe: float | None = None

    for kayit in galeri:
        if len(kayit.vektor) != len(hedef_vektor):
            continue
        mesafe = math.dist(hedef_vektor, kayit.vektor)
        if en_kucuk_mesafe is None or mesafe < en_kucuk_mesafe:
            en_kucuk_mesafe = mesafe
            en_iyi_kayit = kayit

    if en_iyi_kayit is None or en_kucuk_mesafe is None:
        return TanimaSonucu(kisi_id=None, ad_soyad=None, mesafe=None, tanindi=False)

    if en_kucuk_mesafe <= esik_mesafe:
        return TanimaSonucu(
            kisi_id=en_iyi_kayit.kisi_id,
            ad_soyad=en_iyi_kayit.ad_soyad,
            mesafe=round(en_kucuk_mesafe, 6),
            tanindi=True,
        )

    return TanimaSonucu(
        kisi_id=None,
        ad_soyad=None,
        mesafe=round(en_kucuk_mesafe, 6),
        tanindi=False,
    )
