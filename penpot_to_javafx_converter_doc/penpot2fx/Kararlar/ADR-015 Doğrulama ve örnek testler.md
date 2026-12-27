---
durum: kabul
tarih: 2026-12-27
---
# ADR-015 Doğrulama (`p2fx verify`) ve örnek testler

← [[00 Ana Sayfa]] · [[Stage 10 - Doğrulama]]

## Bağlam
SPEC 7: `p2fx verify --out ../myapp`, "derle, testleri ve görsel karşılaştırmayı çalıştır". SPEC 10.1:
- **ViewModel testi:** JavaFX başlatılmadan çalışır; her ekran için örnek test de üretilir.
- **Görsel test:** ekran mock ile açılır ve `reference/<Ekran>.png` ile karşılaştırılır. Eşik konur, fark görseli rapora girer.

Kabul ölçütü: "Tek komutla sonuç ve fark görselleri".

Stage 9'a kadar örnek test üretilmiyordu; görsel karşılaştırma yalnızca bu reponun pytest harness'ındaydı (`tests/java/ImageDiff.java`).

## Kararlar
1. **`p2fx verify [tasarim.penpot] --out DIR`**
   - `mvn -B package` çalışır (testler dahil). Çıktısı `verify/build.log` dosyasına gider; test sonuçları surefire raporlarından sayılır.
   - Her ekran mock ile açılır (`-Dapp.mock.delay=0`, 600 ms bekleme). Ekranın resmi `verify/<Ekran>.png`, referans varsa fark resmi `verify/<Ekran>-diff.png` olarak yazılır. Fark resminde farklı pikseller kırmızı, gerisi soluk referans.
   - Rapor `verify/verify-report.md` içine yazılır: derleme, testler (başarısızlar adıyla), ekran tablosu, resimler, JavaFX CSS uyarıları.
   - Araç yalnızca `verify/` ve `.p2fx/tmp/` altına yazar.
2. **Referans sırası:**
   1. `reference/<Ekran>.png`;
   2. `reference/<Board adı>.png` (Penpot dışa aktarımı board adını dosya adı yapar);
   3. tasarım dosyası verilmişse Penpot'un `.penpot` içinde sakladığı tam boy board resmi (`verify/<Ekran>-penpot.png`).
   Referansı olmayan ekran yalnızca çizilir; bu bilgidir, uyarı değil.
3. **Eşik ve renk toleransı.** Varsayılan eşik ekran başına %3, renk toleransı 48 (Stage 6'daki ölçüm: satış panosu %1,5). `--threshold` ve `--tolerance` ile değişir. Resimler farklı boyuttaysa çizilen resim referans boyutuna ölçeklenir; 2x dışa aktarım da karşılaştırılabilir.
4. **Çıkış kodları** (SPEC 7):
   - 1: derleme, test ya da ekran açma hatası;
   - 2 (`--strict` ile): eşik üstü fark, CSS uyarısı ya da çizilemeyen ekranlar (DISPLAY yok).
   `--skip-build` derlemeyi atlar, var olan jar ile karşılaştırır.
5. **Ekran denetim programı aracın içinde.** `penpot2fx/java/ScreenCheck.java`, verify sırasında `javac` ile `.p2fx/tmp/` altına derlenir ve projenin classpath'iyle çalışır.
   - Üretilen projeye girmez, ürün jar'ına araç kodu konmaz.
   - `javafx-swing` bağımlılığı yok: pikseller elle kopyalanır.
   - JDK `JAVA_HOME`'dan ya da PATH'ten, Maven PATH'ten ya da `--mvn` ile bulunur.
6. **Lock'ta doğrulama bilgisi** (`verify`: paket, artifact, ekran adı, enum sabiti, board, sayfa, kimlikler). Verify tasarım dosyası olmadan çalışabilir. Eski lock'la çalıştırılırsa "yeniden üretin" denir.
7. **Örnek ViewModel testi.** Her ekran için `frontend/src/test/java/<paket>/<Ekran>ViewModelTest.java` üretilir (JUnit 5, `Runnable::run` yürütücüsü, sahte `Navigator`, elle yazılmış sahte API). İçerik:
   - `opensWithoutABackend`: boş API ile açılır; load varsa hata metni gösterir, çökmez.
   - İlk backend eylemi için `<eylem>CallsTheBackend`: isteğin okuduğu girişler örnek değerle doldurulur (`canX()` kancası engellemesin), cevap örnek veriyle.
   - İlk gezinme eylemi için `<eylem>Navigates`.
8. **Örnek test bir kez yazılır** (`Owner.EXAMPLE`). Yoksa yazılır. Varsa dokunulmaz. Kullanıcı silmişse (lock'taki `user_files` listesinde olup diskte yoksa) bir daha yazılmaz.
9. **JUnit kök pom'da.** `junit-jupiter` 5.10.2, test kapsamında, `<dependencies>` içinde; bütün modüllere geçer ve paketlenmez.
   - Modül pom'ları kullanıcının olduğu için oraya eklenmedi; eski projelerde de çalışsın diye.
   - surefire 3.2.5 JUnit Platform'u kendisi buluyor. Hem JUnit 5.10 hem surefire 3.2.5, Maven 3.5.4 ve Java 8+ ile çalışıyor.
   - SPEC 9.3 test kütüphanelerini taşınacaklar arasında zaten sayıyor.
10. **Yeniden üretim** kaybolan adları `src/test/java` içinde de arar. Bir adlandırma örnek testi bozarsa bu `dosya:satır` ile raporlanır.
11. **Rapor (`p2fx-report.md`) "Sıradaki işler"** artık tasarıma göre yazılıyor: rolü olmayan tıklanabilir öğe sayısı, yerleşimsiz board'lar, eksik yazı tipi aileleri, referans resimlerin nasıl konacağı, örnek testler.

## Sonuçlar
- Kullanıcıya bakan yeni yüz:
  - `p2fx verify` ve `verify/` klasörü;
  - `reference/` klasörü;
  - her ekranda örnek test dosyası;
  - kök pom'da JUnit.
- İş makinesinde kurumsal Maven deposunun `junit-jupiter` 5.10.2 ve surefire'ın JUnit Platform sağlayıcısını vermesi gerekiyor ([[Kullanıcıdan Beklenenler]] #4 ile birlikte denenebilir).
- Görsel karşılaştırma için JavaFX bir ekran (DISPLAY) istiyor; yoksa atlanır ve raporlanır.
