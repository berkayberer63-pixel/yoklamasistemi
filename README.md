# Yüz Tanımalı Yoklama Sistemi: Çift Kayıt Engeli ve Rapor

Gönüllü listesi üzerinde çalışan, veritabanı seviyesinde çift kayıt engeli uygulayan, geç kalmayı yapılandırma kurallarıyla hesaplayan ve CSV/Excel devamsızlık raporu üreten yoklama sistemi.

## Yazılım Yığını

- **Python 3.11+**
- **OpenCV (`opencv-python`)** & **`face_recognition`**
- **SQLite 3** (`UNIQUE` ve `CHECK` kısıtları, bileşik indeksler, `GROUP BY` toplulaştırma)
- **Flask 3.x** & **Argon2 (`argon2-cffi`)**
- **pandas 2.x** & **openpyxl**
- **pytest**

## Kurulum

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Mahremiyet ve Kişisel Veri Uyarısı

- Yoklama kaydı ve yüz verisi kişisel veridir; ikisi birleştiğinde kişinin konum/katılım kaydını oluşturur.
- Rıza vermeyen kişi sisteme kesinlikle kaydedilmez.
- Sistem gerçek derslerde veya kampüste izinsiz genel çekimde kullanılmaz; yalnızca rıza vermiş gönüllülerle kurulan sahte oturumlarda çalıştırılır.
- Tüm veriler yerel diskte saklanır, teslimin ardından temizlenir ve rapor görsellerinde yüzler bulanıklaştırılıp isimler maskelenir.
