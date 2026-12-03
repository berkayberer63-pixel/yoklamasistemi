-- Çoklu sınıf yönetimi (1 öğrenci birden fazla sınıfa eklenebilir)

CREATE TABLE IF NOT EXISTS siniflar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kod TEXT NOT NULL UNIQUE,
    ad TEXT NOT NULL,
    olusturma_zamani TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS kisi_sinif (
    kisi_id INTEGER NOT NULL REFERENCES kisiler(id) ON DELETE CASCADE,
    sinif_id INTEGER NOT NULL REFERENCES siniflar(id) ON DELETE CASCADE,
    PRIMARY KEY (kisi_id, sinif_id)
);

CREATE INDEX IF NOT EXISTS idx_kisi_sinif_sinif
    ON kisi_sinif (sinif_id, kisi_id);

INSERT OR IGNORE INTO siniflar (kod, ad) VALUES
    ('BM202', 'Veri Yapıları'),
    ('BM222', 'Veri Tabanı Yönetim Sistemleri'),
    ('BM327', 'Yazılım Mühendisliği');
