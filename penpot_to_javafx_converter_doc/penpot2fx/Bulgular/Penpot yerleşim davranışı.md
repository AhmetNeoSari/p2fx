---
durum: güncel
tarih: 2026-12-27
---
# Penpot yerleşim davranışı

← [[00 Ana Sayfa]] · [[ADR-010 Yerleşim eşlemesi]]

Açık örneklerde ölçülenler ve JavaFX'le karşılaştırırken öğrenilenler.

## Penpot
- **Grid yüzde izi**, aralıklar düşülmeden iç boyutun yüzdesidir. Satış panosunda 4 × %25 + 4 aralık iç genişliği aşıyor; Penpot taşırıyor (son kart sağ boşluğa giriyor).
- **Sarmalı flex** (`layoutWrapType: wrap`) tasarımcıların çoğunda açık. Öğeler çoğu zaman tek satıra sığıyor ve `space-between` kullanılıyor.
- **Grid hücresi:** `alignSelf/justifySelf` (`auto` = board'un `layoutAlignItems/JustifyItems`'ı). Varsayılan başlangıç. Bazı hücrelerde yazım hatalı `podition` anahtarı var.
- **Saklanan konumlar her zaman yerleşimin sonucu değil.** "going up" grubunda ok, metnin üstüne binmiş konumda saklı. Penpot yeniden yerleştirince düzelir; karşılaştırmada sapma gibi görünür.
- **Kök board içeriği aşabilir** (Prototype örneği `Home`: 780 px board, 1064 px içerik). Görüntüleyici kaydırır.
- **Boolean şekillerde** `content` boş olabiliyor; çizim için alt şekillerden hesaplamak gerekir ([[Stage 06 - Stil]]).
- Örneklerdeki sayılar:
  - kısıt: yerleşimsiz frame çocuklarında `scale` 979, `left/top` 259, `center` 4;
  - metin: `auto-width` 425, `auto-height` 216, `fixed` 132;
  - justify: `space-between` 109, `around` 3, `evenly` 3;
  - `align-self` 64;
  - grid izi: `flex` 379, `fixed` 53, `auto` 41, `percent` 16.

## JavaFX
- `GridPane` yüzdesi aralıklar düşüldükten sonraki alanın yüzdesidir. Yüzde toplamı 100'ü aşarsa ağırlık gibi davranır.
- `snapToPixel` her boyutu ve aralığı ayrı ayrı yukarı yuvarlar. Çok sayıda kesirli parça kayma biriktirir.
- `Shape` düğümünün yerleşim sınırları kenar çizgisini içerir (Penpot'unki içermez).
- `ScrollPane` `fitToWidth/Height` içeriği görünüm alanına uydurur, ama içeriğin en küçük boyutunun altına indirmez. Dikey kaydırma çubuğu genişlikten 14 px alır.
- `Node.snapshot` sahnenin yerleşim geçişini çalıştırır ve kökü yeniden sahne boyutuna getirir. Pencere boyutunu taklit etmek için o boyutta bir `Scene` kurmak gerekir.
- Bir düğüme aynı öznitelik iki kez yazılırsa FXML yüklenmez (`ParseError`). Gizli ve mutlak konumlu öğede `managed` iki kez yazılıyordu.
- Yakalanmamış istisnada JavaFX iş parçacığı JVM'i açık tutar; test programı `System.exit` ile çıkmalı.
