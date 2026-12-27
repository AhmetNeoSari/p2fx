---
durum: kabul
tarih: 2026-12-27
---
# ADR-009 Yeniden üretim ve yeniden adlandırma

← [[00 Ana Sayfa]] · [[Stage 04 - Yeniden Üretim]]

## Bağlam
SPEC 6 şunları ister:
- katman adı değişince Java adı kendiliğinden değişmesin;
- `--accept-renames` ile uygulansın ve elle yazılmış dosyada değişmesi gereken yerler listelensin;
- silinen öğe ile silinen ekran raporlansın;
- yazma bütün olsun ve ikinci çalıştırmada `git diff` boş kalsın.

Bu ADR, bunların nasıl uygulandığını toplar. Yazma ve sahiplik kuralları [[ADR-008 Üretilen proje düzeni ve sahiplik]] içinde.

## Kararlar
1. **Sabitleme analyzer'da yapılır.** Rol ataması biter bitmez lock'taki ad (`ids`: `sayfaId/şekilId` → `Ekran` ya da `Ekran.javaAdı`) şeklin kimliğine geri yazılır. Böylece yaml anahtarları, istek alanları, gezinme hedefleri ve üretilen bütün sınıflar tutarlı kalır. Generator'lar adlandırmadan habersizdir.
2. **`overrides` ile verilen ad sabitlenmez.** O ad kullanıcının `p2fx.yaml`'da bilerek yazdığı addır ve hemen uygulanır.
3. **Bekleyen adlandırma** `rename-pending` uyarısıdır: `--strict` ile çıkış kodu 2 olur. Java dosyaları değişmez; yalnızca rapor ve lock güncellenir.
4. **Kabulden sonra yaml'daki eski adlar takma addır.**
   - `p2fx.yaml` kullanıcınındır ve yazılmaz. Eski ad (`actions: login:`, `request: [..]`, `screens: Login:`, `onSuccess`, `startScreen`) yeni ad olarak okunur ve her biri satır numaralı `rename-yaml` uyarısı verir.
   - Takma ad, yaml onu kullandığı sürece lock'ta (`aliases`) kalır. Böylece kabulden sonraki düz üretim de çalışır; yaml'ı düzeltmek acil olmaz.
   - Bu olmasaydı bir kısır döngü oluşurdu: kabul, yaml eski adı kullandığı için hata verirdi; yaml önceden değiştirilse bu kez sabitlenmiş adla tutmazdı.
5. **Kaybolan adlar.**
   - Her ekranın elle yazılmış kodun kullanabileceği üretilmiş adları lock'ta `names` olarak tutulur (`exported_names`: Api, istek/cevap sınıfları ve getter'ları, özellikler, kancalar, `@FXML` alanları, `Screen` sabiti...).
   - Yeni üretimde kaybolanlar her modülün `src/main/java` klasöründe aranır; yorum ve metin sabitleri atlanır. Bulunanlar `dosya:satır` olarak raporlanır.
   - Kabul edilen adlandırmada yeni karşılık da önerilir: `canLogin → canSignIn`.
   - Elle yazılmış kodda hâlâ geçen adlar `vanished` olarak lock'ta kalır ve kod düzeltilene kadar her üretimde yeniden listelenir.
6. **Silinen öğe:** üretilen kodu kalkar. Kullanıcının `@Override` metodu derleme hatası verir; SPEC'e göre bu istenen davranıştır. Rapor öğeyi (`Login.forgotPassword`) ve etkilenen satırları söyler.
7. **Silinen ya da adı değişen ekran:** kullanıcı dosyaları silinmez. Lock'taki `user_files` listesinde olup artık üretilmeyenler "sahipsiz" diye listelenir.
8. **`p2fx diff`:** `generate` ile aynı hazırlığı yapar (`_prepare`) ama yazmaz. Yeni, değişen ve silinen dosyaları, elle değiştirilmiş üretilmiş dosyaları ve yeniden üretim özetini verir. `--accept-renames` adlandırmanın etkisini gösterir, `--patch` satır farkını verir. Değişiklik olması kullanıcı hatası değildir; çıkış kodu 0'dır (`--strict` ile uyarıda 2).
9. **Hiçbir şey değişmediyse lock da yeniden yazılmaz.** Böylece dosyaların zaman damgası bile oynamaz.

## Sonuçlar
- Tasarımcı katman adını değiştirdiğinde uygulama kırılmaz; kabul edilene kadar eski adla derlenir.
- Kabul edilince derleme hataları raporun listelediği satırlarda çıkar (Java testiyle doğrulandı).
