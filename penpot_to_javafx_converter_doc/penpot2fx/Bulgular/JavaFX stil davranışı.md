---
durum: aktif
guncelleme: 2026-12-27
---
# JavaFX stil davranışı

← [[00 Ana Sayfa]] · [[Stage 06 - Stil]] · [[ADR-011 Stil eşlemesi]]

Stage 6'da JavaFX 17 ve JDK 11 üzerinde denenerek öğrenilenler.

## Yazı tipleri
- JavaFX CSS'te ağırlık eşleştirmesi bir aile içinde yalnızca **Regular** ve **Bold** arasında çalışıyor. `-fx-font-weight: 500` Poppins'i Medium'a götürmüyor.
- Medium ve SemiBold gibi dosyalar `name` tablosunun 1 numaralı alanında kendi ailelerini bildiriyor ("Poppins Medium"). JavaFX bu dosyalara yalnızca o adla ulaşıyor. Asıl aile adı 16 numaralı alanda (typographic family).
- `Font.loadFont(stream, 12)` dosyayı süreç boyunca kaydediyor. Aynı dosyayı ikinci kez yüklemek zararsız.
- Değişken (variable) yazı tipinde JavaFX yalnızca varsayılan örneği gösteriyor. Google Fonts'ta Karla yalnızca değişken sürümle geliyor; statik TTF gerekli.

## Metin ölçüsü
- Penpot tek satırlık metin kutusunun yüksekliği `ceil(lineHeight × punto)`. Örneklerin hepsinde tuttu.
- JavaFX çok satırlı metinde satırlar arasına yazı tipinin "line gap" değerini ekliyor. Satır adımı = `yükseklik("Ag\nAg") − yükseklik("Ag")`. Penpot'un satır adımına ulaşmak için `lineSpacing = lineHeight × punto − adım`.
- `Label` dolguyu (padding) tam piksele yuvarlıyor, yüksekliği yukarı yuvarlıyor. Yarım piksellik simetrik dolgu 14 px metni 19 px yapıyordu; dolgu tabandan (floor) hesaplanınca düzeldi.

## CSS
- **Bilinmeyen özellik sessizce yok sayılıyor**: `-fx-stroke-linecap` gibi bir yazım hatası hiçbir iz bırakmıyor. Yalnızca değer hataları günlüğe düşüyor. Bu yüzden üretici bir izin listesi tutuyor.
- Değer ve ayrıştırma hataları `java.util.logging` ile stderr'e gidiyor. İki satır: kaynak (`javafx.css.CssParser declaration`, `javafx.scene.CssStyleHelper calculateValue`, `com.sun.javafx.css.StyleManager ...`), sonra `WARNING: ...` iletisi.
- `-fx-effect` yalnızca `dropshadow(...)` ve `innershadow(...)` kabul ediyor, tek efekt. Bulanıklık ve zincir için FXML `<effect>` gerekiyor. CSS'te `-fx-effect` varsa FXML'deki efekti eziyor.
- `-fx-border-color` gradyan kabul ediyor. Eski "gradyan kenarlık düz renge" yaklaşıklığı gereksizmiş.
- `-fx-background-image` içindeki `url(...)` stil dosyasına göre çözülüyor. Ekran CSS'i `frontend/<ekran>/` altında, görseller `frontend/images/` altında → `../images/x.png`.
- `-fx-background-radius` arka plan görselini kırpmıyor.

## Görseller
- JavaFX `Image`: PNG, JPEG, GIF, BMP. **WebP yok** (JavaFX 17 ve 21). Prototype örneğindeki 4 görsel WebP.

## Şekiller ve efektler
- `Shape.union/subtract/intersect` her çağrıda yeni bir `Path` döndürüyor. Sonuç, işlenen şekillerin dönüşümlerini (layoutX, rotate) hesaba katıyor.
- `SVGPath.fillRule` FXML'de `EVEN_ODD` olarak verilebiliyor.
- `Scale` dönüşümü çizgi kalınlığını da ölçekliyor. Penpot path noktalarını dönüştürüyor, kalınlığı korunuyor.
- `GaussianBlur.radius` en çok 63, `DropShadow.radius` en çok 127.
- `node.localToScene(node.getLayoutBounds())` dönüşümleri içeriyor, efektleri içermiyor. Yerleşim ölçümü efektlerden etkilenmiyor.

## Kontroller (Stage 7)
- Tab sırası alt düğüm sırasıdır (`TraversalEngine`, varsayılan politika). `viewOrder` yalnızca çizim ve tıklama sırasını değiştiriyor, Tab sırasını değiştirmiyor. İkisi bu sayede ayrılabiliyor.
- `ScrollPane` varsayılan olarak odak alıyor: ekranı sarınca ilk Tab ona gidiyordu.
- `TextArea` Tab'ı karakter olarak yazıyor, Ctrl+Tab ile geçiyor. Olay süzgecinde Tab'ı tüketip Ctrl'li bir `KEY_PRESSED` olayı göndermek geçişi sağlıyor.
- `ScrollPane` sahne köküyse ekranın stil dosyaları ekranın FXML köküne bağlı, `.root` kuralı bu dosyalarda **hiçbir düğüme** uymuyor. Orada tanımlanan değişken (`-p2fx-focus-color`) çözülmüyor ve `ClassCastException: String cannot be cast to Paint` uyarısı veriyor.
- Kenarlık kalınlığı içeriği içeri itiyor (Region insets = kenar + dolgu). Penpot'un iç çizgisi itmiyor. Durumda kenar kalınlığı değişince dolgu farkla telafi edilmeli.
- Modena pasif kontrolü `-fx-opacity: 0.4` ile soluklaştırıyor. Tasarlanmış pasif durumda `-fx-opacity: 1` yazılmalı.
- `CheckBox`/`RadioButton` kutuyu metnin solunda kendi çiziyor. Dolgu kutu + metin bloğunun çevresine uygulanıyor.
- `ImageView` `javafx.scene.image` paketinde ve Region değil: `prefWidth` gibi özellikler FXML yüklemesini düşürüyor; boyut `fitWidth/fitHeight`.
- `pseudoClassStateChanged` + `applyCss()` ile durum renkleri pencere göstermeden ölçülebiliyor (`tests/java/ControlsCheck.java`). Tab da `KeyEvent` gönderilerek sürülebiliyor.

## Tablolar, listeler, combo'lar (Stage 9)
- `TableView.CONSTRAINED_RESIZE_POLICY` ilk yerleşimde kolonların `prefWidth`'ini yok sayıyor, genişliği eşit bölüyor. Tasarım oranını korumak için politika kullanılmadı. Kolonlar her yerleşim geçişinden sonra (`needsLayoutProperty`) oranla ve tam piksele aşağı yuvarlanarak dağıtılıyor; yukarı yuvarlama 1px'lik yatay kaydırma çubuğu çıkarıyordu.
- Dikey kaydırma çubuğu görünürken genişliği kolonlardan düşülmeli; yoksa yatay çubuk çıkıyor.
- Kolon başlığındaki `Label` kendi tercih genişliğinde kalıp ortalanıyor; `-fx-alignment` tek başına işe yaramıyor. `.column-header .label { -fx-max-width: 100000 }` ve `.column-header { -fx-padding: 0 }` gerekiyor.
- Başlık yüksekliği `.column-header { -fx-size: … }` ile, satır yüksekliği `-fx-cell-size` ile veriliyor. İkisi de Modena'ya özgü özellik; CSS izin listesine eklendi.
- `ComboBox`'ın buton hücresi (`> .list-cell`) Modena'dan kendi dolgusunu alıyor; tasarımın dolgusu üstüne binince metin kırpılıyor.
- 1px kenarlıklı tablo içerikten 2px yiyor. Tasarımdaki satırlar tabloyu tam dolduruyorsa dikey kaydırma çubuğu çıkıyor. Kabul edildi; tasarımda tabloya 2px pay bırakmak yetiyor.
- `ListView`/`TableView` boşken `placeholder` düğümünü gösteriyor; Modena varsayılanı İngilizce "No content in table". Her ekran kendi `Label`'ını veriyor.
- `ListChangeListener` `setAll` / `add` / `set` başına bir olay alıyor. Toplu uygulama olay sayısını azaltmıyor, yalnızca UI'ya aktarma sayısını azaltıyor (1004 değişiklik ≤3 aktarım).

## Tablo hücresi ve çizilmiş checkbox
- `TableCellSkinBase.layoutChildren` alt padding'i yükseklikten ikinci kez düşüyor (JavaFX 17 bayt kodunda görüldü). Ortalı metni yukarı almak için hücreye farkın yarısı, normal `Label`'a tamamı verilir.
- Tasarımda çizilen kutu ve tik, `CheckBox` / `RadioButton`'ın `graphic`'i olur; JavaFX'in kendi `.box`/`.mark`'ı (`.radio`/`.dot`) padding 0 ve saydam yapılır, `:selected` iki görünüşten birini gösterir.
