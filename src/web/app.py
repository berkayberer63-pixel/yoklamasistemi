"""Flask web uygulaması: oturum açma, rızalı kayıt, yoklama alma, düzeltme defteri ve rapor indirme."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from src.auth import kullanici_dogrula
from src.config import UygulamaAyarlari, ayarlari_yukle
from src.db import baglanti_ac, oturum_katilim_ozeti
from src.migrate import migrationlari_uygula
from src.recognizer import (
    BaseRecognizer,
    FaceRecognitionAdapter,
    OpenCVRecognizer,
)
from src.reports import (
    csv_disa_aktar,
    donem_devamsizlik_ozeti_df,
    duzeltme_defteri_df,
    excel_rapor_olustur,
    oturum_katilim_listesi_df,
)
from src.rules import (
    YoklamaServisi,
    gonullu_kaydet,
    kisi_siniflarini_guncelle,
    oturum_ac,
    oturumu_kapat,
    sinif_olustur,
    yoklama_duzelt,
)


def _deterministik_vektor(anahtar: str) -> list[float]:
    """Kamera/dlib olmadığında gönüllü numarasından deterministik 3 boyutlu demo vektörü üretir."""
    ozet = hashlib.sha256(anahtar.encode("utf-8")).digest()
    return [round(ozet[i] / 255.0, 4) for i in range(3)]


def _base64_goruntu_coz(veri_url: str) -> np.ndarray | None:
    """Tarayıcıdan gelen data URL / base64 görüntüyü OpenCV BGR matrisine çözer."""
    if not veri_url:
        return None
    ham = veri_url.split(",", 1)[1] if "," in veri_url else veri_url
    try:
        baytlar = base64.b64decode(ham)
    except Exception:
        return None
    dizi = np.frombuffer(baytlar, dtype=np.uint8)
    if dizi.size == 0:
        return None
    return cv2.imdecode(dizi, cv2.IMREAD_COLOR)


def _varsayilan_tanıyıcı_sec(ayarlar: UygulamaAyarlari) -> BaseRecognizer:
    try:
        return FaceRecognitionAdapter(algilama_modeli=ayarlar.tanima.algilama_modeli)
    except RuntimeError:
        return OpenCVRecognizer()


def create_app(
    db_yolu: str | Path | None = None,
    ayarlar: UygulamaAyarlari | None = None,
    recognizer: BaseRecognizer | None = None,
) -> Flask:
    """Flask uygulamasını yapılandırır ve döndürür."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.secret_key = os.environ.get("YOKLAMA_SECRET_KEY", "yoklama-yerel-gelistirme-anahtari")

    aktif_ayarlar = ayarlar or ayarlari_yukle()
    hedef_db = str(db_yolu or aktif_ayarlar.depolama.veritabani_yolu)
    tanıyıcı = recognizer or _varsayilan_tanıyıcı_sec(aktif_ayarlar)

    migrationlari_uygula(db_yolu=hedef_db)

    def db_al():
        if "db_conn" not in g:
            g.db_conn = baglanti_ac(hedef_db)
        return g.db_conn

    @app.teardown_appcontext
    def db_kapat(_exc: Any) -> None:
        conn = g.pop("db_conn", None)
        if conn is not None:
            conn.close()

    def giris_gerekli(fn):
        @wraps(fn)
        def sarmal(*args, **kwargs):
            if "kullanici" not in session:
                return redirect(url_for("giris"))
            return fn(*args, **kwargs)

        return sarmal

    @app.context_processor
    def sablon_degiskenleri():
        return {
            "aktif_kullanici": session.get("kullanici"),
            "ayarlar": aktif_ayarlar,
        }

    @app.route("/giris", methods=["GET", "POST"])
    def giris():
        if request.method == "POST":
            kullanici_adi = request.form.get("kullanici_adi", "")
            parola = request.form.get("parola", "")
            kullanici = kullanici_dogrula(db_al(), kullanici_adi, parola)
            if kullanici is None:
                flash("Kullanıcı adı veya parola hatalı.", "hata")
                return render_template("giris.html"), 401
            session["kullanici"] = kullanici
            flash(f"Hoş geldiniz, {kullanici['ad_soyad']}.", "basari")
            return redirect(url_for("panel"))
        return render_template("giris.html")

    @app.route("/cikis")
    def cikis():
        session.pop("kullanici", None)
        flash("Oturum kapatıldı.", "bilgi")
        return redirect(url_for("giris"))

    @app.route("/")
    @giris_gerekli
    def panel():
        conn = db_al()
        sayilar = {
            "gonullu": conn.execute("SELECT COUNT(*) FROM kisiler WHERE aktif = 1").fetchone()[0],
            "oturum": conn.execute("SELECT COUNT(*) FROM ders_oturumlari").fetchone()[0],
            "yoklama": conn.execute("SELECT COUNT(*) FROM yoklama_kayitlari").fetchone()[0],
            "duzeltme": conn.execute("SELECT COUNT(*) FROM duzeltme_defteri").fetchone()[0],
        }
        son_oturumlar = conn.execute(
            """
            SELECT
                d.id,
                d.ders_kodu,
                d.oturum_adi,
                d.baslangic_zamani,
                d.durum,
                COALESCE(SUM(CASE WHEN y.durum = 'geldi' THEN 1 ELSE 0 END), 0) AS geldi_sayisi,
                COALESCE(SUM(CASE WHEN y.durum = 'gec' THEN 1 ELSE 0 END), 0) AS gec_sayisi,
                COALESCE(SUM(CASE WHEN y.durum = 'gelmedi' THEN 1 ELSE 0 END), 0) AS gelmedi_sayisi,
                COUNT(y.id) AS toplam_kayit
            FROM ders_oturumlari d
            LEFT JOIN yoklama_kayitlari y ON y.ders_oturumu_id = d.id
            GROUP BY d.id, d.ders_kodu, d.oturum_adi, d.baslangic_zamani, d.durum
            ORDER BY d.baslangic_zamani DESC, d.id DESC
            LIMIT 6
            """
        ).fetchall()
        return render_template("panel.html", sayilar=sayilar, son_oturumlar=son_oturumlar)

    @app.route("/gonulluler", methods=["GET", "POST"])
    @giris_gerekli
    def gonulluler():
        conn = db_al()
        if request.method == "POST":
            ogrenci_no = request.form.get("ogrenci_no", "").strip()
            ad_soyad = request.form.get("ad_soyad", "").strip()
            riza_onayi = request.form.get("riza_onayi") == "1"

            if not ogrenci_no or not ad_soyad:
                flash("Öğrenci no ve ad soyad zorunludur.", "hata")
                return redirect(url_for("gonulluler"))

            vektor: list[float] | None = None
            goruntu_verildi = False
            goruntu = None

            kamera_veri = request.form.get("kamera_goruntu", "").strip()
            dosya = request.files.get("yuz_fotografi")

            if kamera_veri:
                goruntu_verildi = True
                goruntu = _base64_goruntu_coz(kamera_veri)
            elif dosya and dosya.filename:
                goruntu_verildi = True
                baytlar = np.frombuffer(dosya.read(), dtype=np.uint8)
                goruntu = cv2.imdecode(baytlar, cv2.IMREAD_COLOR)

            if goruntu_verildi:
                if goruntu is None:
                    flash("Gönderilen yüz görüntüsü okunamadı.", "hata")
                    return redirect(url_for("gonulluler"))
                vektor = tanıyıcı.yuz_vektoru_cikar(goruntu)
                if vektor is None:
                    flash(
                        "Görüntüde yüz algılanamadı. Lütfen kameraya doğrudan bakarak tekrar deneyin.",
                        "hata",
                    )
                    return redirect(url_for("gonulluler"))
            else:
                vektor = _deterministik_vektor(ogrenci_no)

            try:
                yeni_kisi_id = gonullu_kaydet(conn, ogrenci_no, ad_soyad, riza_onayi, vektor)
                secilen_siniflar = [int(s) for s in request.form.getlist("sinif_ids")]
                if secilen_siniflar:
                    kisi_siniflarini_guncelle(conn, yeni_kisi_id, secilen_siniflar)
                flash(f"{ad_soyad} rıza onayıyla gönüllü listesine eklendi.", "basari")
            except Exception as exc:
                flash(f"Kayıt başarısız: {exc}", "hata")
            return redirect(url_for("gonulluler"))

        kisiler_ham = conn.execute(
            """
            SELECT id, ogrenci_no, ad_soyad, riza_onayi, riza_tarihi, aktif
            FROM kisiler
            ORDER BY ogrenci_no ASC
            """
        ).fetchall()
        siniflar = conn.execute(
            "SELECT id, kod, ad FROM siniflar ORDER BY kod ASC"
        ).fetchall()
        kisi_sinif_baglari = conn.execute(
            """
            SELECT ks.kisi_id, s.id AS sinif_id, s.kod
            FROM kisi_sinif ks
            JOIN siniflar s ON s.id = ks.sinif_id
            ORDER BY s.kod ASC
            """
        ).fetchall()
        sinif_haritasi: dict[int, list[dict[str, object]]] = {}
        for bag in kisi_sinif_baglari:
            sinif_haritasi.setdefault(int(bag["kisi_id"]), []).append(
                {"id": int(bag["sinif_id"]), "kod": str(bag["kod"])}
            )
        kisiler = [
            {
                "id": int(k["id"]),
                "ogrenci_no": str(k["ogrenci_no"]),
                "ad_soyad": str(k["ad_soyad"]),
                "riza_onayi": int(k["riza_onayi"]),
                "riza_tarihi": str(k["riza_tarihi"]),
                "siniflar": sinif_haritasi.get(int(k["id"]), []),
                "sinif_ids": [s["id"] for s in sinif_haritasi.get(int(k["id"]), [])],
            }
            for k in kisiler_ham
        ]
        return render_template("gonulluler.html", kisiler=kisiler, siniflar=siniflar)

    @app.route("/siniflar", methods=["POST"])
    @giris_gerekli
    def sinif_ekle():
        kod = request.form.get("kod", "").strip()
        ad = request.form.get("ad", "").strip()
        try:
            sinif_olustur(db_al(), kod, ad)
            flash(f"{kod.upper()} sınıfı eklendi.", "basari")
        except Exception as exc:
            flash(f"Sınıf eklenemedi: {exc}", "hata")
        return redirect(url_for("gonulluler"))

    @app.route("/gonulluler/<int:kisi_id>/siniflar", methods=["POST"])
    @giris_gerekli
    def gonullu_sinif_guncelle(kisi_id: int):
        sinif_ids = [int(s) for s in request.form.getlist("sinif_ids")]
        try:
            kisi_siniflarini_guncelle(db_al(), kisi_id, sinif_ids)
            flash("Öğrencinin sınıf kayıtları güncellendi.", "basari")
        except Exception as exc:
            flash(f"Sınıf güncellenemedi: {exc}", "hata")
        return redirect(url_for("gonulluler"))

    @app.route("/oturumlar", methods=["GET", "POST"])
    @giris_gerekli
    def oturumlar():
        conn = db_al()
        if request.method == "POST":
            ders_kodu = request.form.get("ders_kodu", "").strip()
            oturum_adi = request.form.get("oturum_adi", "").strip()
            baslangic = request.form.get("baslangic_zamani", "").strip()
            if not ders_kodu or not oturum_adi:
                flash("Ders kodu ve oturum adı zorunludur.", "hata")
                return redirect(url_for("oturumlar"))

            baslangic_dt = (
                datetime.strptime(baslangic.replace("T", " "), "%Y-%m-%d %H:%M")
                if baslangic
                else datetime.now()
            )
            oturum_id = oturum_ac(
                conn,
                ders_kodu,
                oturum_adi,
                baslangic_dt,
                session["kullanici"]["id"],
            )
            flash("Yeni ders oturumu açıldı.", "basari")
            return redirect(url_for("oturum_detay", oturum_id=oturum_id))

        liste = conn.execute(
            """
            SELECT id, ders_kodu, oturum_adi, baslangic_zamani, bitis_zamani, durum
            FROM ders_oturumlari
            ORDER BY baslangic_zamani DESC, id DESC
            """
        ).fetchall()
        return render_template("oturumlar.html", oturumlar=liste)

    @app.route("/oturumlar/<int:oturum_id>")
    @giris_gerekli
    def oturum_detay(oturum_id: int):
        conn = db_al()
        oturum = conn.execute(
            "SELECT * FROM ders_oturumlari WHERE id = ?", (oturum_id,)
        ).fetchone()
        if oturum is None:
            flash("Ders oturumu bulunamadı.", "hata")
            return redirect(url_for("oturumlar"))

        ozet = oturum_katilim_ozeti(conn, oturum_id)
        kayitlar = conn.execute(
            """
            SELECT y.id, k.ogrenci_no, k.ad_soyad, y.yoklama_zamani,
                   y.gecikme_dakika, y.durum, y.tanima_mesafesi, y.kaynak
            FROM yoklama_kayitlari y
            JOIN kisiler k ON k.id = y.kisi_id
            WHERE y.ders_oturumu_id = ?
            ORDER BY y.yoklama_zamani ASC
            """,
            (oturum_id,),
        ).fetchall()
        gonullu_listesi = conn.execute(
            "SELECT id, ogrenci_no, ad_soyad FROM kisiler WHERE aktif = 1 ORDER BY ogrenci_no ASC"
        ).fetchall()
        siniflar = conn.execute(
            """
            SELECT s.id, s.kod, s.ad, COUNT(ks.kisi_id) AS ogrenci_sayisi
            FROM siniflar s
            LEFT JOIN kisi_sinif ks ON ks.sinif_id = s.id
            GROUP BY s.id, s.kod, s.ad
            ORDER BY s.kod ASC
            """
        ).fetchall()
        varsayilan_sinif_id = None
        for s in siniflar:
            if str(s["kod"]).upper() == str(oturum["ders_kodu"]).upper():
                varsayilan_sinif_id = int(s["id"])
                break
        if varsayilan_sinif_id is None and siniflar:
            varsayilan_sinif_id = int(siniflar[0]["id"])
        return render_template(
            "oturum_detay.html",
            oturum=oturum,
            ozet=ozet,
            kayitlar=kayitlar,
            gonulluler=gonullu_listesi,
            siniflar=siniflar,
            varsayilan_sinif_id=varsayilan_sinif_id,
            varsayilan_zaman=datetime.now().strftime("%Y-%m-%dT%H:%M"),
        )

    @app.route("/oturumlar/<int:oturum_id>/yoklama", methods=["POST"])
    @giris_gerekli
    def oturum_yoklama_al(oturum_id: int):
        conn = db_al()
        zaman_str = request.form.get("yoklama_zamani", "").strip()
        yoklama_zamani = (
            datetime.strptime(zaman_str.replace("T", " "), "%Y-%m-%d %H:%M")
            if zaman_str
            else datetime.now()
        )
        servis = YoklamaServisi(conn, aktif_ayarlar, tanıyıcı)

        dosya = request.files.get("kare_fotograf")
        if dosya and dosya.filename:
            baytlar = np.frombuffer(dosya.read(), dtype=np.uint8)
            kare = cv2.imdecode(baytlar, cv2.IMREAD_COLOR)
            if kare is None:
                flash("Yüklenen fotoğraf okunamadı.", "hata")
                return redirect(url_for("oturum_detay", oturum_id=oturum_id))
            try:
                sonuc = servis.kareden_yoklama_al(
                    oturum_id, kare, yoklama_zamani, kaynak="fotograf"
                )
            except Exception as exc:
                flash(f"Yoklama alınamadı: {exc}", "hata")
                return redirect(url_for("oturum_detay", oturum_id=oturum_id))
        else:
            secilen_ids = request.form.getlist("kisi_ids")
            if not secilen_ids:
                flash("Karede taranacak en az bir gönüllü seçin veya fotoğraf yükleyin.", "hata")
                return redirect(url_for("oturum_detay", oturum_id=oturum_id))

            vektor_listesi: list[list[float]] = []
            for kid in secilen_ids:
                satir = conn.execute(
                    "SELECT yuz_vektoru FROM kisiler WHERE id = ? AND yuz_vektoru IS NOT NULL",
                    (int(kid),),
                ).fetchone()
                if satir:
                    vektor_listesi.append(json.loads(satir["yuz_vektoru"]))

            try:
                sonuc = servis.kareden_yoklama_al(
                    oturum_id, vektor_listesi, yoklama_zamani, kaynak="kamera"
                )
            except Exception as exc:
                flash(f"Yoklama alınamadı: {exc}", "hata")
                return redirect(url_for("oturum_detay", oturum_id=oturum_id))

        kaydedilen = sum(1 for s in sonuc.sonuclar if s.islem == "kaydedildi")
        tekrar = sum(1 for s in sonuc.sonuclar if s.islem == "zaten_alindi")
        taninmayan = sum(1 for s in sonuc.sonuclar if s.islem == "taninmadi")
        flash(
            f"Kare işlendi ({sonuc.algilanan_yuz_sayisi} yüz): "
            f"{kaydedilen} kaydedildi, {tekrar} zaten alındı (çift kayıt engeli), {taninmayan} tanınmadı.",
            "basari" if kaydedilen > 0 else "bilgi",
        )
        return redirect(url_for("oturum_detay", oturum_id=oturum_id))

    @app.route("/oturumlar/<int:oturum_id>/yoklama_kamera", methods=["POST"])
    @giris_gerekli
    def oturum_yoklama_kamera(oturum_id: int):
        veri = request.get_json(silent=True) or {}
        kare = _base64_goruntu_coz(str(veri.get("goruntu", "")))
        if kare is None:
            return jsonify({"hata": "Kamera görüntüsü okunamadı."}), 400

        zaman_str = str(veri.get("yoklama_zamani", "")).strip()
        yoklama_zamani = (
            datetime.strptime(zaman_str.replace("T", " "), "%Y-%m-%d %H:%M")
            if zaman_str
            else datetime.now()
        )

        conn = db_al()
        servis = YoklamaServisi(conn, aktif_ayarlar, tanıyıcı)
        try:
            sonuc = servis.kareden_yoklama_al(
                oturum_id, kare, yoklama_zamani, kaynak="kamera"
            )
        except Exception as exc:
            return jsonify({"hata": str(exc)}), 400

        kayitlar = conn.execute(
            """
            SELECT y.id, k.ogrenci_no, k.ad_soyad, y.yoklama_zamani,
                   y.gecikme_dakika, y.durum, y.tanima_mesafesi, y.kaynak
            FROM yoklama_kayitlari y
            JOIN kisiler k ON k.id = y.kisi_id
            WHERE y.ders_oturumu_id = ?
            ORDER BY y.yoklama_zamani ASC
            """,
            (oturum_id,),
        ).fetchall()

        return jsonify(
            {
                "algilanan_yuz_sayisi": sonuc.algilanan_yuz_sayisi,
                "sonuclar": [
                    {
                        "islem": s.islem,
                        "kisi_id": s.kisi_id,
                        "ad_soyad": s.ad_soyad,
                        "durum": s.durum,
                        "gecikme_dakika": s.gecikme_dakika,
                        "mesafe": s.mesafe,
                    }
                    for s in sonuc.sonuclar
                ],
                "ozet": oturum_katilim_ozeti(conn, oturum_id),
                "kayitlar": [
                    {
                        "ogrenci_no": str(k["ogrenci_no"]),
                        "ad_soyad": str(k["ad_soyad"]),
                        "yoklama_zamani": str(k["yoklama_zamani"]),
                        "gecikme_dakika": float(k["gecikme_dakika"]),
                        "durum": str(k["durum"]),
                        "kaynak": str(k["kaynak"]),
                    }
                    for k in kayitlar
                ],
            }
        )

    @app.route("/oturumlar/<int:oturum_id>/kapat", methods=["POST"])
    @giris_gerekli
    def oturum_kapat_route(oturum_id: int):
        sinif_id_ham = request.form.get("sinif_id", "").strip()
        sinif_id = int(sinif_id_ham) if sinif_id_ham else None
        try:
            eklenen = oturumu_kapat(db_al(), oturum_id, sinif_id=sinif_id)
            flash(f"Yoklama bitirildi. {eklenen} kişi 'gelmedi' olarak işaretlendi.", "bilgi")
        except Exception as exc:
            flash(f"Oturum kapatılamadı: {exc}", "hata")
        return redirect(url_for("oturum_detay", oturum_id=oturum_id))

    @app.route("/duzeltmeler/ekle", methods=["POST"])
    @giris_gerekli
    def duzeltme_ekle():
        yoklama_kaydi_id = int(request.form.get("yoklama_kaydi_id", "0"))
        yeni_durum = request.form.get("yeni_durum", "")
        yeni_kisi_ham = request.form.get("yeni_kisi_id", "").strip()
        yeni_kisi_id = int(yeni_kisi_ham) if yeni_kisi_ham else None
        gerekce = request.form.get("gerekce", "")

        try:
            yoklama_duzelt(
                db_al(),
                yoklama_kaydi_id=yoklama_kaydi_id,
                degistiren_kullanici=session["kullanici"]["kullanici_adi"],
                yeni_durum=yeni_durum,
                gerekce=gerekce,
                yeni_kisi_id=yeni_kisi_id,
            )
            flash("Düzeltme uygulandı ve düzeltme defterine kaydedildi.", "basari")
        except Exception as exc:
            flash(f"Düzeltme başarısız: {exc}", "hata")
        return redirect(url_for("panel"))

    @app.route("/raporlar/indir/<string:tur>")
    @giris_gerekli
    def rapor_indir(tur: str):
        conn = db_al()
        rapor_klasoru = Path(aktif_ayarlar.depolama.rapor_klasoru)
        if tur == "donem_ozeti_csv":
            dosya = csv_disa_aktar(
                donem_devamsizlik_ozeti_df(conn),
                rapor_klasoru / "donem_devamsizlik_ozeti.csv",
            )
        elif tur == "oturum_katilim_csv":
            dosya = csv_disa_aktar(
                oturum_katilim_listesi_df(conn),
                rapor_klasoru / "oturum_katilim_listesi.csv",
            )
        elif tur == "duzeltme_defteri_csv":
            dosya = csv_disa_aktar(
                duzeltme_defteri_df(conn),
                rapor_klasoru / "duzeltme_defteri.csv",
            )
        elif tur == "excel":
            dosya = excel_rapor_olustur(conn, rapor_klasoru / "yoklama_donem_raporu.xlsx")
        else:
            flash("Geçersiz rapor türü.", "hata")
            return redirect(url_for("panel"))

        return send_file(dosya.resolve(), as_attachment=True)

    return app
