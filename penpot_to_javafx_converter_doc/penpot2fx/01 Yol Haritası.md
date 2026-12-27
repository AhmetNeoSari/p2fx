---
durum: aktif
---
# Yol Haritası

← [[00 Ana Sayfa]]

Kaynak: `SPEC.md` Bölüm 10.2. Her aşama çalışan bir şey bırakır; kabul ölçütü sağlanmadan sonrakine geçilmez. Stage 3'ten sonra gerçek tasarımla deneme başlayabilir; geri bildirime göre 5-9 sırası değişebilir.

- [x] [[Stage 00 - Temel]]: `pytest` ve `p2fx --help` çalışır
- [x] [[Stage 01 - Okuma]]: Aynı tasarımın üç düzeni aynı modeli verir. Üç açık örnek dosya hatasız okunur, şekil sayıları tabloyla tutar.
- [x] [[Stage 02 - Anlam]]: Login örneğinde ekran, 2 giriş, 1 buton ve 1 backend eylemi bulunur
- [x] [[Stage 03 - İnce Dilim]]: `mvn` ile derlenir, açılır, buton mock'u çağırır. `backend` içine JavaFX import'u derlenmez.
- [x] [[Stage 04 - Yeniden Üretim]]: SPEC Bölüm 6'daki her durumun testi var
- [x] [[Stage 05 - Yerleşim]]: Örnekler üç pencere boyutunda beklenen konumda
- [x] [[Stage 06 - Stil]]: CSS uyarısı sıfır. Görsel fark eşiğin altında.
- [x] [[Stage 07 - Kontroller]]: Klavyeyle gezilebilir. Bütün durumlar görünür.
- [x] [[Stage 08 - Gezinme]]: Prototip bağları uygulamada çalışır
- [ ] [[Stage 09 - Veri]]: Mock tabloyu doldurur. Backend olmadan her durum gösterilebilir.
- [ ] [[Stage 10 - Doğrulama]]: Tek komutla sonuç ve fark görselleri
- [ ] [[Stage 11 - Taşıma]]: Ağ kapalıyken temiz klasörde kurulup proje üretir ve derler; bütün ikililer glibc 2.28 ile çalışır
