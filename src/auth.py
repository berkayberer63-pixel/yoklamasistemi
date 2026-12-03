"""Argon2 parola hashleme ve kullanıcı kimlik doğrulama modülü."""

from __future__ import annotations

import sqlite3

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HASHER = PasswordHasher()


def parola_hashle(parola: str) -> str:
    """Düz metin parolayı Argon2id ile hashler."""
    if not parola or len(parola) < 4:
        raise ValueError("Parola en az 4 karakter olmalıdır.")
    return _HASHER.hash(parola)


def parola_dogrula(parola_hash: str, parola: str) -> bool:
    """Argon2 hash'i ile düz metin parolayı doğrular."""
    try:
        return _HASHER.verify(parola_hash, parola)
    except VerifyMismatchError:
        return False


def kullanici_olustur(
    conn: sqlite3.Connection,
    kullanici_adi: str,
    parola: str,
    ad_soyad: str,
    rol: str = "ogretim_uyesi",
) -> int:
    """Yeni kullanıcıyı Argon2 parola hash'i ile veritabanına kaydeder."""
    parola_hash = parola_hashle(parola)
    with conn:
        imlec = conn.execute(
            """
            INSERT INTO kullanicilar (kullanici_adi, parola_hash, ad_soyad, rol)
            VALUES (?, ?, ?, ?)
            """,
            (kullanici_adi.strip(), parola_hash, ad_soyad.strip(), rol),
        )
    return int(imlec.lastrowid)


def kullanici_dogrula(
    conn: sqlite3.Connection,
    kullanici_adi: str,
    parola: str,
) -> dict[str, object] | None:
    """Kullanıcı adı ve parolayı doğrular; geçerliyse kullanıcı bilgilerini döndürür."""
    satir = conn.execute(
        """
        SELECT id, kullanici_adi, parola_hash, ad_soyad, rol
        FROM kullanicilar
        WHERE kullanici_adi = ?
        """,
        (kullanici_adi.strip(),),
    ).fetchone()
    if satir is None:
        return None
    if not parola_dogrula(str(satir["parola_hash"]), parola):
        return None

    return {
        "id": int(satir["id"]),
        "kullanici_adi": str(satir["kullanici_adi"]),
        "ad_soyad": str(satir["ad_soyad"]),
        "rol": str(satir["rol"]),
    }
