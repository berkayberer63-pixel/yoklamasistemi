-- BM 222: Veritabanı Şeması, UNIQUE/CHECK Kısıtları ve Bileşik İndeksler

CREATE TABLE IF NOT EXISTS kullanicilar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kullanici_adi TEXT NOT NULL UNIQUE,
    parola_hash TEXT NOT NULL CHECK (length(parola_hash) > 0),
    ad_soyad TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'ogretim_uyesi' CHECK (rol IN ('admin', 'ogretim_uyesi', 'asistan')),
    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS kisiler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ogrenci_no TEXT NOT NULL UNIQUE,
    ad_soyad TEXT NOT NULL,
    riza_onayi INTEGER NOT NULL CHECK (riza_onayi = 1),
    riza_tarihi TEXT NOT NULL,
    yuz_vektoru TEXT,
    aktif INTEGER NOT NULL DEFAULT 1 CHECK (aktif IN (0, 1)),
    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS ders_oturumlari (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ders_kodu TEXT NOT NULL,
    oturum_adi TEXT NOT NULL,
    baslangic_zamani TEXT NOT NULL,
    bitis_zamani TEXT,
    durum TEXT NOT NULL DEFAULT 'acik' CHECK (durum IN ('acik', 'kapali')),
    olusturan_kullanici_id INTEGER REFERENCES kullanicilar(id) ON DELETE SET NULL,
    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS yoklama_kayitlari (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ders_oturumu_id INTEGER NOT NULL REFERENCES ders_oturumlari(id) ON DELETE CASCADE,
    kisi_id INTEGER NOT NULL REFERENCES kisiler(id) ON DELETE CASCADE,
    yoklama_zamani TEXT NOT NULL,
    gecikme_dakika REAL NOT NULL DEFAULT 0.0 CHECK (gecikme_dakika >= 0.0),
    durum TEXT NOT NULL CHECK (durum IN ('geldi', 'gec', 'gelmedi')),
    tanima_mesafesi REAL CHECK (
        tanima_mesafesi IS NULL OR (tanima_mesafesi >= 0.0 AND tanima_mesafesi <= 2.0)
    ),
    kaynak TEXT NOT NULL DEFAULT 'kamera' CHECK (kaynak IN ('kamera', 'fotograf', 'manuel', 'duzeltme')),
    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CONSTRAINT uq_yoklama_oturum_kisi UNIQUE (ders_oturumu_id, kisi_id)
);

CREATE TABLE IF NOT EXISTS duzeltme_defteri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    yoklama_kaydi_id INTEGER NOT NULL REFERENCES yoklama_kayitlari(id) ON DELETE CASCADE,
    degistiren_kullanici TEXT NOT NULL,
    eski_durum TEXT NOT NULL CHECK (eski_durum IN ('geldi', 'gec', 'gelmedi')),
    yeni_durum TEXT NOT NULL CHECK (yeni_durum IN ('geldi', 'gec', 'gelmedi')),
    eski_kisi_id INTEGER REFERENCES kisiler(id) ON DELETE SET NULL,
    yeni_kisi_id INTEGER REFERENCES kisiler(id) ON DELETE SET NULL,
    gerekce TEXT NOT NULL CHECK (length(trim(gerekce)) >= 5),
    degisiklik_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Bileşik indeksler (oturum bazlı, kişi bazlı, ders zamanı ve düzeltme geçmişi sorguları için)
CREATE INDEX IF NOT EXISTS idx_yoklama_oturum_durum
    ON yoklama_kayitlari (ders_oturumu_id, durum);

CREATE INDEX IF NOT EXISTS idx_yoklama_kisi_durum
    ON yoklama_kayitlari (kisi_id, durum);

CREATE INDEX IF NOT EXISTS idx_oturum_ders_baslangic
    ON ders_oturumlari (ders_kodu, baslangic_zamani);

CREATE INDEX IF NOT EXISTS idx_duzeltme_kayit_zaman
    ON duzeltme_defteri (yoklama_kaydi_id, degisiklik_zamani);
