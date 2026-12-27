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
