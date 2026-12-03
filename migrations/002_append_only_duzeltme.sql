-- Düzeltme defteri için veritabanı seviyesinde append-only (yalnızca ekleme) koruması

CREATE TRIGGER IF NOT EXISTS trg_duzeltme_defteri_no_update
BEFORE UPDATE ON duzeltme_defteri
BEGIN
    SELECT RAISE(ABORT, 'duzeltme_defteri append-only tablodur; kayit guncellenemez.');
END;

CREATE TRIGGER IF NOT EXISTS trg_duzeltme_defteri_no_delete
BEFORE DELETE ON duzeltme_defteri
BEGIN
    SELECT RAISE(ABORT, 'duzeltme_defteri append-only tablodur; kayit silinemez.');
END;
