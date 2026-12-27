---
durum: kabul
tarih: 2026-12-27
---
# ADR-013 Gezinme, overlay ve include

← [[00 Ana Sayfa]] · [[Stage 08 - Gezinme]]

## Bağlam
SPEC 5.4: `navigate` → `goTo`, `prev-screen` → `back`, overlay → `openDialog`/`closeDialog`, ViewModel `Stage`/`Scene` görmez, animasyonlar raporlanır. SPEC 3.1: `include` → `fx:include`, paylaşılan parça. Kabul ölçütü: "Prototip bağları uygulamada çalışır". Stage 3'te `Navigator` vardı ama diyaloglar ayrı pencerede açılıyordu ve overlay ayarları (konum, karartma, dışarı tıklama) kayboluyordu. Penpot'un davranışı kaynak koddan okundu → [[Penpot prototip davranışı]].

## Kararlar
1. **Diyaloglar aynı pencerede, ekranın üstündeki bir katmanda açılır.**
   - Penpot overlay'leri böyle gösteriyor. Örneklerdeki overlay'ler (satış panosunun kenar menüsü ve bildirim paneli, Prototype'taki filtre) ekranın belli bir yerine yapışık. Ayrı pencere bunu veremez.
   - Sahne kökü bir `StackPane`: altta ekranın `ScrollPane`'i, üstte overlay katmanı. Ekran değişince açık overlay'ler kapanır (Penpot gibi).
   - `dialog:` rolü ve yaml `onSuccess` ile açılan diyalog `Overlay.DIALOG` kullanır: ortada, karartılmış, modal.
2. **Konum Penpot'un kuralıyla, çalışma anında hesaplanır.**
   - `manual`: bağın bulunduğu board'dan (bağ bir board'daysa kendisinden) uzaklık.
   - Ötekiler (`center`, `top-left` ... `bottom-right`): overlay `positionRelativeTo` şeklinin kutusu içinde hizalanır. O şekil ekranın kendisiyse ya da yoksa pencere kullanılır.
   - Referans şekil FXML'de `p2fx-anchor-<özet>` sınıfını alır. Overlay katmanı her yerleşim geçişinde düğümün sahnedeki kutusunu okur, böylece pencere büyüyünce overlay referansla birlikte kayar. Kontrolün içindeki bir şekil referanssa kontrolün kendisi kullanılır, çünkü kontrolün parçaları ayrı düğüm değil.
3. **Modallık Penpot'taki gibi.** Penpot arka plan katmanını yalnızca "karart" ya da "dışarı tıklayınca kapan" seçiliyse çiziyor. Öyle overlay'ler modal:
   - arka plan tıklamaları yutar; karartma `rgba(0,0,0,0.2)` (Penpot `viewer.scss`);
   - Tab overlay'in içinde döner;
   - açılınca ilk kontrole odak verilir, kapanınca odak eski yerine döner.
   Öteki overlay'ler ekranı kullanılabilir bırakır; aynı bağla (toggle) kapatılabilir.
4. **API.**
   - `Overlay` sınıfı: `Overlay.at(Position, anchor, x, y).dimmed().closeOnClickOutside()`. Düz Java; ViewModel `javafx.scene` görmez.
   - `Navigator`'a `openDialog(Screen, Overlay)`, `toggleDialog(Screen, Overlay)` ve `closeDialog(Screen)` eklendi. Hepsi `default` metot, yani Navigator'ı uygulayan bir test sınıfı bozulmaz.
   - Hedefsiz `close-overlay` bağın bulunduğu overlay'i kapatır. `FxNavigator.isDialogOpen(Screen)` testler için.
5. **Geçiş animasyonları** `animation-ignored` bilgi düzeyinde raporlanır (SPEC 5.4). `click` dışındaki olaylar (`mouse-enter`, `mouse-leave`, `after-delay`) çevrilmez, uyarı verilir. Örneklerde yalnızca Prototype'ın "button states" gösteriminde var; o da durum varyantlarıyla zaten çözülüyor ([[ADR-012 Kontroller ve durumlar]]).
6. **`include:Ad` bir parçadır.**
   - Ekran gibi kendi FXML, CSS, `View`, `ViewModelBase` ve kullanıcının `ViewModel`'ini alır (aynı klasör düzeni: `frontend/<parça>/`). Sözleşme, mock ve backend tarafı da ekranlardaki gibidir.
   - `Screen` enum'una girmez, gidilemez.
   - Parça ilk kullanımından kurulur. Ekranlar onu `<fx:include source="/.../SidebarView.fxml">` ile ekler. Yerleşim özellikleri (`HBox.hgrow`, `ConstraintPane.frame`, boyutlar) include öğesinde durur ve yüklenen köke uygulanır. Kaynak yolu sınıf yolu kökünden verilir; jar içinde `..` çözümüne güvenilmedi.
   - Parçanın stil dosyası kendi kökünde (`stylesheets="@parca.css"`). Renk değişkenleri çevreleyen ekranın `.p2fx-screen` kökünden miras alınır. Kök `p2fx-part` sınıfını taşır.
   - ViewModel **tek ve paylaşılır**: `ViewFactory` ilk gösterimde kurar ve etkinleştirir, kapatmaz. Menüdeki seçim ya da başlıktaki canlı değer ekran değişince kaybolmaz.
   - Sonraki kullanımlar ilkinden farklıysa (`include-differs`) uyarılır; parça adı bir ekran adıyla aynıysa (`include-name`) hata verilir. `p2fx.yaml` `screens:` altında parça adı da geçer.
7. **`overrides` anahtarı `Sayfa/id:<kimlik>`.** Penpot şekil kimlikleri yalnızca sayfa içinde benzersiz. Satış örneğinin koyu tema sayfası açık temanın kopyası ve aynı kimlikleri taşıyor, bu yüzden `id:` iki şekle uyuyordu. Belirsizlik hatası artık sayfalı anahtarı öneriyor.

8. **Ayrı pencere seçeneği** (kullanıcı: "ayrı pencerede açılması gereken diyaloglar var", 2026-12-27).
   - `p2fx.yaml`: `screens: <Dialog>: { window: modal | modeless }`. Yazılmazsa dialog ekranın üstünde açılır (1. madde).
   - Seçim tasarımda değil `p2fx.yaml`'da, çünkü Penpot'ta "ayrı pencere" diye bir overlay ayarı yok. Yeni bir rol adı (`window:Ad`) tasarımcıya yük olurdu.
   - Pencere ana pencereye bağlı (`initOwner`) ve board boyutunda; JavaFX onu ana pencerenin ortasına koyar, boyutu değiştirilebilir. Başlığı ekran adı.
   - `modal`: `WINDOW_MODAL`, ana pencere kilitli. `modeless`: ikisi birlikte kullanılır.
   - Ekran değişince overlay'ler ve modal pencereler kapanır. Modeless pencere açık kalır: bağımsız bir pencere (örneğin canlı veri izleme) ekran değişince kaybolmamalı.
   - Pencereye giden bağın overlay konumu ve karartması kullanılmaz, bilgi olarak raporlanır (`overlay-window`). `window` bir ekranda ya da parçada hata verir.
   - API: `Screen.window()` (`NONE`, `MODAL`, `MODELESS`), `Navigator.toggleDialog(Screen)`, `FxNavigator(stage, urlOpener, windowShower)`. `windowShower` pencereyi gösterir (varsayılan `Stage::show`); kullanıcı simge ya da konum için, testler pencere açmamak için kullanır.
   - Kapanış kaydı navigator'da tutulur, pencerenin `hidden` olayına bağlı değil. Hiç gösterilmemiş pencerenin `hide()` çağrısı olay üretmiyor; kullanıcının kapatma düğmesi ise `onHidden` ile yakalanır.

## Sonuçlar
- Gezinme test tasarımında bağ türlerinin hepsi çalışan uygulamada sürülüp ölçüldü: navigate, back, açma, toggle, kapatma, URL; manual, center ve top-right konumları; karartma; dışarı tıklama; Tab'ın overlay'de kalması.
- Satış örneğinde bildirim paneli 1800'lük ekranın sağ kenarına (x = 1359), genişletilmiş menü kenar çubuğunun üstüne oturuyor. Prototype örneğinde filtre overlay'i butonun ortasına göre açılıyor.
- Kullanıcıya bakan değişiklik: diyaloglar varsayılan olarak ayrı pencere değil; ayrı pencere `p2fx.yaml` `window:` ile seçilir (8. madde). `tests/java/WindowCheck.java` pencere göstermeden sürer: başlık, modallık, sahip, boyut, pencere içindeki yerleşim, toggle, kapatma düğmesi, ekran değişiminde modal/modeless farkı.
- Açık: animasyonlar, hover/delay olayları, overlay açıkken ekran kaydırılırsa overlay kaymaz (bir sonraki yerleşim geçişine kadar).
