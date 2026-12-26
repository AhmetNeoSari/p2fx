---
durum: kabul
tarih: 2026-12-26
---
# ADR-008 Üretilen proje düzeni ve sahiplik

← [[00 Ana Sayfa]] · [[Stage 03 - İnce Dilim]]

## Bağlam
SPEC 4-6, beş modüllü bir Maven projesi ve elle yazılan kodun yeniden üretimde kaybolmamasını (generation gap) ister. Bu ADR, Stage 3'te verilen düzen, sahiplik ve davranış kararlarını toplar. Kullanıcıya bakan adlar (`pressPump()`, `requestValve(value)`, `onPump(...)`, `onPressure(double)`) kullanıcıya soruldu ve "devam" ile kabul edildi.

## Kararlar
1. **Paketler** (P = proje paketi, varsayılan `com.example.myapp`):
   - `P.contract`: `Backend`, `Backends`, `NotImplemented`, `NotImplementedException`, `Subscription`
   - `P.contract.<ekran>`: `XApi`, `XListener`, enum'lar, `<Eylem>Request` / `<Eylem>Response`, `XLoadResponse`
   - `P.frontend`: `Screen`, `Navigator`, `ScreenViewModel`, `Scheduler`, `Coalescer`, `ViewSupport`, `ViewFactory`, `FxNavigator`, `tokens.css`, `messages.properties`
   - `P.frontend.<ekran>`: `XViewModelBase`, `XViewModel`, `XViewBase`, `XView`, `XView.fxml`, `<ekran>.css`
   - `P.mock`, `P.backend.RealBackend`, `P.app` (`MainApp`, `Launcher`)
   - `<ekran>` = ekran adının küçük harfli ASCII hâli. İki ekran aynı pakete düşerse hata verilir.
2. **Her ekranın bir Api'si var** (boş olsa bile). Böylece kullanıcının ViewModel kurucusu `(XApi api, Navigator navigator, Executor ui)` tasarım değişse de sabit kalır.
3. **Sahiplik:**

| Sahip | Dosyalar |
|---|---|
| Araç (her üretimde yazılır) | kök `pom.xml`, `src/main/generated`, `src/main/generated-resources`, ServiceLoader dosyaları, `.p2fx/lock.json`, `p2fx-report.md` |
| Kullanıcı (yalnızca yoksa oluşturulur) | modül pom'ları, `.gitignore`, `overrides.css` (en son yüklenir), `*ViewModel`, `*View`, `MockBackend`, `RealBackend`, `p2fx.yaml` |

   Modül pom'larının kullanıcıya ait olması, kullanıcının kendi bağımlılıklarını eklemesi içindir. Ortak ayarlar (sürümler, eklentiler, build-helper) araca ait kök pom'dadır.
4. **Derleme:** `maven.compiler.release=11`. Bu ayar, JavaFX içeren bir JDK'da (Liberica Full, Zulu FX) bile `contract`/`backend`/`mock-backend` içinde `import javafx` derlenmemesini sağlar, çünkü ct.sym JavaFX içermez. Eklenti sürümleri Maven 3.5.4 ile uyumlu seçildi (`versions.py` `MAVEN_PLUGINS`).
5. **Çalıştırma:** `app` modülü bağımlılıkları `target/lib` altına kopyalar ve jar manifestine sınıf yolunu yazar: `java -jar app/target/<artifactId>.jar`. Backend seçimi `-Dapp.backend=mock|real` (varsayılan mock).
6. **ViewModel kancaları:** backend/command eylemleri `canX()`, `onXSuccess(resp)`, `onXFailure(Throwable)` ve `xRunningProperty()` alır. Gezinme `final` bir metottur ve `canX()` kancası vardır. Yerel eylem `onX()` çağırır.
7. **Epoch:** `activate()`/`deactivate()` bir sayaç tutar. Ekrandan çıkıldıktan sonra gelen cevaplar atılır. `call()` eşzamanlı istisnayı ve null `CompletionStage`'i yakalar.
8. **Canlı değer:** stream değerleri `Coalescer` ile `maxRate`'e kısılır (bekleyen en fazla bir aktarım). Event değerleri `ui.execute` ile aktarılır. Abonelik `startFeeds`'te açılır, `stopFeeds`'te kapanır.
9. **Görünüm:**
   - status: enum değeri pseudo-class olur (`:on`, `:fault`), boolean ise `:on`/`:off` olur.
   - switch: bağlı olmayan bir `ToggleButton`dur. Tıklanınca onaylı değere döner ve isteği gönderir; ekranda yalnızca backend'in onayladığı değer görünür. İstek sürerken `:pending`.
10. **Mock:** gecikme `-Dapp.mock.delay` (varsayılan 400 ms), hata `-Dapp.mock.fail=eylem,Ekran.eylem,*`. Stream değerleri tohumlu rastgele yürüyüşle 60 Hz'de üretilir; ilk değer abonelikte hemen gelir.
11. **Yazma:**
    - Her şey önce bellekte üretilir, sonra `.p2fx/tmp` altına yazılır ve `os.replace` ile yerine taşınır. Hata olursa yedeklerden geri dönülür.
    - Elle değiştirilmiş üretilmiş dosya (hash'i lock ile tutmuyor) üretimi durdurur; `--force` ile ezilir. Kullanıcı dosyalarına `--force` ile de yazılmaz.
    - Artık üretilmeyen dosyalar silinir.
    - Lock'u olmayan, içinde `p2fx.yaml` ve `.git` dışında bir şey bulunan klasör reddedilir.
12. **Lock kimlikleri** `sayfaId/şekilId` biçimindedir: Penpot şekil kimlikleri yalnızca sayfa içinde benzersizdir ([[Penpot dosya formatı]]).
13. **messages.properties UTF-8:** Java 9 ve sonrası kaynak paketlerini UTF-8 okur; Türkçe metin dosyada okunur kalır.
14. **Tasarlanmamış kontrol:** dolgu ve kenarlık yoksa Modena'nın varsayılan görünümü korunur (görünmez kontrol olmasın). Bu durum raporlanır.

## Sonuçlar
- Kullanıcı davranışı yalnızca `*ViewModel`/`*View` içine yazar; yeniden üretim bu dosyalara dokunmaz (Ek B 5 testle doğrulandı).
- Rapor, backend'in uygulaması gereken sözleşmeyi ekran ekran listeler.
