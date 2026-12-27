---
durum: kabul
tarih: 2026-12-27
---
# ADR-010 Yerleşim eşlemesi

← [[00 Ana Sayfa]] · [[Stage 05 - Yerleşim]]

## Bağlam
SPEC 5.1, Penpot yerleşimlerinin (flex, grid, kısıtlar, boyutlandırma, kırpma, kaydırma) JavaFX'e çevrilmesini ister. Pencere boyutu değişebilir ([[ADR-002 Hedef ortam ve açık soruların cevapları]]). JavaFX'in hazır kutuları Penpot'un her kuralını karşılamıyor. Bu ADR, aradaki farkın nasıl kapatıldığını toplar. Ölçümler [[Penpot yerleşim davranışı]] notunda.

## Kararlar
1. **Flex → HBox/VBox, sarmalı flex → FlowPane.**
   - `space-between/around/evenly`, büyüyen (`hgrow/vgrow ALWAYS`) boşluk `Region`'larıyla yapılır. Kutunun `spacing` değeri 0 olur, boşlukların en küçük boyutu gap kadardır.
   - `space-around`, öğe başına iki yarım boşlukla tam karşılanır.
   - Ana eksende `fill` olan bir öğe varsa dağılım yapılmaz; Penpot'ta da yer kalmaz.
   - Sarmalı flex, öğeler tasarım boyutunda tek satıra sığıyorsa ve `fill` ya da dağılım kullanıyorsa HBox/VBox olur, raporlanır. FlowPane bu ikisini yapamaz; Penpot dosyalarında `wrap` çoğu zaman alışkanlıktan açık.
   - FlowPane'de satırlar blok olarak `align-content`'e, satır içindeki öğeler `align-items`'a göre hizalanır.
2. **align-self** hizalı bir sarmalayıcı kutuyla yapılır. JavaFX kutuları bütün çocukları aynı hizalar. `stretch` çapraz eksende `max=Infinity` demektir.
3. **Boyutlandırma.**
   - `fix`: `min = pref = max` (USE_PREF).
   - `fill`: `min 0`, `max Infinity`, kutuda `grow`.
   - `auto`: `min = max = USE_PREF`. Böylece `fillWidth` auto öğeyi esnetmez.
   - `auto-width` metin sarılmaz ve kısaltılmaz.
4. **Grid → GridPane.**
   - Bütün izler `fr` ise ağırlıklar yüzdeye çevrilir. Karışıksa `fr` izleri eşit büyür (farklı ağırlıklar raporlanır).
   - Penpot yüzdeyi aralıklar düşülmeden iç boyuttan alır, JavaFX aralıkları düştükten sonra. Yüzde bu oranla ölçeklenir.
   - Grid o eksende hiç boyut değiştirmiyorsa (`fix`) yüzde izi doğrudan piksel olur. Taşan tasarım da birebir çıkar.
   - Hücre hizası `valignment/halignment` olur (varsayılan başlangıç). `fr` izi içeriğin en küçük boyutunun altına inmez; içerik üst üste binmez, pencere kayar.
5. **Kısıtlar → üretilen `ConstraintPane`.**
   - AnchorPane `center` ve `scale` yapamadığı için üretilen bir yardımcı kullanılır. Her çocuk tasarımdaki kutusunu (`frame`) ve yatay/dikey kısıtını FXML statik özelliğiyle taşır.
   - En küçük boyut çocuklardan hesaplanır: sabit kenara bağlı çocuk görünür kalır; esneyen çocuk kendi içeriğinin altına inmez.
   - Yalnızca boyutu değişebilen yerleşimsiz board'larda kullanılır: kök, `fill/auto` çocuk, esneyen kısıtlı çocuk. Sabit board düz `Pane` kalır (mutlak konum).
   - Grup çocukları kısıtları yok sayar (Penpot'ta da gruplar ölçeklenir).
6. **Ekranlar `ScrollPane` içinde (FxNavigator).** `fitToWidth/Height` ile ekran pencereye uyar. Pencere ekranın en küçük boyutundan küçükse kaydırma çıkar. Kök board'un içeriği tasarım boyutunu aşıyorsa (mobil ekranlarda sık), kök büyür ve kaydırılır; Penpot görüntüleyicisi de böyle davranır. `LoadedView.root()` sarmasız kalır.
7. **Kırpma** yalnızca içerik board'u gerçekten aşıyorsa (`showContent` kapalı) `ViewSupport.clipToBounds` ile yapılır. Gereksiz klip yok.
8. **Döndürülmüş öğe** kutuda bir `Group` içine konur. Penpot döndürülmüş dış hattı yerleştirir; `Group` sınırları dönmeyi içerir.
9. **Piksel yuvarlama.** Kesirli izli GridPane'de, dağılım boşluklu kutuda ve kesirli boyutlu çocuğu olan kutuda `snapToPixel=false` yazılır. JavaFX her parçayı yukarı yuvarlar ve hata birikir; çubuk grafikte uçta 5 px'e çıkıyordu.
10. **Doğrulama.**
    - `tests/java/LayoutDump` ekranı gerçek pencere gibi (ScrollPane, pencere boyutunda Scene) yerleştirir ve her şeklin sahne kutusunu yazar.
    - `tests/layout_check.py` bunu tasarımdaki kutularla karşılaştırır. Vektörlerde kenar çizgisi payı tanınır; dönmüş öğeler ve içi boş path'ler atlanır. Her dalın ilk yanlış düğümü "kök neden" sayılır.
    - Metinsiz "lab" tasarımı üç pencere boyutunda analitik beklentilerle sınanır. Satış panosu tasarım boyutunda sınanır (metin dışı sapma < %5).

## Sonuçlar
- Satış panosu tasarım boyutunda: metin dışı 460 şeklin 16'sı 1 px'ten fazla sapıyor (başta %90'dı). Kalan kök nedenlerin çoğu metin genişliği: Poppins kurulu değil, yedek yazı tipi daha geniş ([[Stage 06 - Stil]]).
- Üretilen koda iki yardımcı eklendi: `ConstraintPane`, `ViewSupport.clipToBounds`. İkisi de üretilmiş dosyadır; kullanıcının kancaları değişmedi.
- Bilinen yaklaşımlar raporda Stage 5 notu olarak yer alır: sarmalı flex'te dağılım, karışık `fr` ağırlıkları, taşan grid yüzdeleri, kısıtla boyutlanmayan vektörler.
