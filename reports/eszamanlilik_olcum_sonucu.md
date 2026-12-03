# Çift Kayıt Engeli ve Eşzamanlılık Ölçüm Sonucu

## 1. Aynı Kişi 10 Kez Okutma Ölçümü
- Toplam okutma: 10
- Kaydedildi: 1
- Zaten alındı (UNIQUE engeli): 9
- SQL `COUNT(*)` sonucu: **1**

## 2. İki İş Parçacığı (Thread) Eşzamanlı INSERT Ölçümü
- Eşzamanlı thread: 2
- Kaydedildi: 1
- Zaten alındı (UNIQUE engeli): 1
- SQL `COUNT(*)` sonucu: **1**
