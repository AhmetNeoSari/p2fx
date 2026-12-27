---
durum: kabul
tarih: 2026-12-27
---
# ADR-012 Kontroller ve durumlar

← [[00 Ana Sayfa]] · [[Stage 07 - Kontroller]]

## Bağlam
SPEC 5.3 kontrollerin durumlarını (üzerinde, basılı, pasif, odak, seçili) ve varyantları ister. Kabul ölçütü: "Klavyeyle gezilebilir. Bütün durumlar görünür." Penpot'ta durumlar ayrı çizilmiş varyantlardır; JavaFX'te aynı düğümün pseudo-class'larıdır. Bu ADR, ikisinin nasıl eşlendiğini ve klavye gezintisinin nasıl sağlandığını toplar. Ölçümler [[JavaFX stil davranışı]] ("Kontroller" bölümü).

## Kararlar
1. **Durum, aynı varyant kümesindeki kardeşten okunur** (`analyzer/states.py`).
   - Ekrandaki kopyanın bileşeni bir varyant kümesindeyse (`variantId`), kümenin silinmemiş diğer üyelerine bakılır.
   - Kardeş, ancak **tek bir özelliği** bir duruma karşılık geliyorsa alınır. Öteki farklar yalnızca doğru/yanlış değerli olabilir (örnek: `icon: true/false`). Böylece "secondary, hover" "primary"nin hover'ı sayılmaz.
   - Aynı durum için birden çok aday varsa en az farklı olan, eşitlikte kimliği küçük olan seçilir (belirlenimci).
   - Stil, kardeşin ana kopyasından (`mainInstanceId`) okunur. Ana kopya yoksa `state-missing` uyarısı verilir.
2. **Durum adları sabit tabloyla, Türkçe dahil.**
   - Özellik adı `state`, `status`, `durum` ya da `hal` olabilir.
   - Değerler `fold` ile (Türkçe harf tablosu, küçük harf) eşlenir: hover/hovered/üzerinde → `hover`; pressed/basılı → `pressed`; disabled/pasif/devre dışı → `disabled`; focused/odak → `focused`; selected/seçili → `selected`; default/varsayılan → temel görünüm.
   - Anahtarda (`switch`) doğru/yanlış değerleri (`on/off`, `açık/kapalı`) → `:on`/`:off`. Seçilebilir kontrolde (checkbox, toggle, radio) seçili değer → `:selected`.
   - Bunların dışındaki değer `status` rolünde enum durumudur. Pseudo-class adı `ViewSupport.bindState` ile aynı kuralla üretilir: enum sabiti, küçük harf, `_` → `-` ("Arıza" → `ariza`).
3. **Her durum kendi CSS kuralını alır, yalnızca farkla.**
   - Kardeşin görünümü temel görünümle aynı yoldan (`box_props`) CSS'e çevrilir ve yalnızca değişen özellikler yazılır: `#kaydet:hover { ... }`.
   - Metin rengi farklıysa `-fx-text-fill`. Pasif durum tasarlandıysa `-fx-opacity: 1`, çünkü Modena pasif kontrolü soluklaştırır ve tasarlanan rengi bozar.
   - Kenar kalınlığı değişirse dolgu telafi edilir. JavaFX kenarlığı içeriği içeri iter, Penpot'un iç çizgisi itmez. Telafi edilmezse odakta metin kayar.
   - Varyanttaki efektler (gölge) durum kuralına alınmaz, raporlanır.
4. **Tasarlanmamış durumlar için hafif varsayılan.** Dolgusu ya da kenarlığı olan (tasarlanmış) etkileşimli kontrolde Modena'nın görünümü sıfırlandığı için durumlar kaybolur. Bu yüzden varsayılanlar:
   - üzerinde 0,85, basılı 0,7 (yalnız buton, bağlantı ve toggle), pasif 0,4 opaklık;
   - seçili toggle ve açık anahtar için içe gölge;
   - durum değerleri tasarlanmamış `status` için raporda not.
   Dolgusu ve kenarlığı olmayan kontrol Modena görünümünde kalır; durumlarını Modena verir.
5. **Odak her zaman görünür.**
   - `:focused` kuralı tasarımdaki odak görünümünü alır ve üstüne `-p2fx-focus-color` renginde 2 px'lik, 3 px dışarıda bir halka ekler. Kenarlar CSS listesiyle birleşir (`-fx-border-color: tasarım, halka`).
   - Örnek dosyalardaki odak varyantları çoğu zaman görünmez (saydam çizgi). Halka bu yüzden tasarıma bırakılmadı.
   - Renk değişkenleri `tokens.css` içinde `.p2fx-screen` sınıfında. Ekran kökü bu sınıfı alır. `.root` sahne köküdür, o da ekranı saran `ScrollPane`; ekranın stil dosyaları oraya ulaşmaz. Bu yüzden değişken çözülmüyor ve JavaFX CSS uyarısı veriyordu.
6. **Tab sırası okuma sırasıdır, çizim sırası korunur.**
   - JavaFX Tab sırası, alt düğümlerin sırasıdır. Penpot'ta bu sıra katman (çizim) sırasıdır ve okuma sırasıyla ilgisi yoktur.
   - Flex kapsayıcıda sıra zaten akış sırası. Yerleşimsiz (Pane, ConstraintPane) ve grid kapsayıcıda, odaklanabilir kontrol içeren iki ya da daha çok alt düğüm varsa alt düğümler okuma sırasına dizilir: grid hücresi, yoksa üst sonra sol.
   - Çizim sırası `viewOrder` ile korunur: son çizilen en küçük değeri alır.
   - Ekranı saran `ScrollPane` odak almaz; Tab doğrudan ilk kontrole gider.
   - `TextArea`, Tab'ı karakter olarak yazar. `ViewSupport.tabMovesFocus` Tab'ı odak geçişine çevirir; Ctrl+Tab metin alanında çalışmaya devam eder.
7. **Simge + metin butonu `graphic` olur.**
   - Flex düzenli, sarmasız bir Labeled kontrolde metni içeren öğe dışındaki görünür alt öğeler simgedir. Bunlar `<graphic>` içinde çizilir. Birden çok simge varsa bir HBox/VBox'a girer.
   - Simgeler metnin hep aynı yanındaysa `contentDisplay` LEFT/RIGHT/TOP/BOTTOM olur; metin yoksa `GRAPHIC_ONLY`. İki yanda simge varsa `graphic` kullanılmaz ve raporlanır.
   - `graphicTextGap` = flex aralığı. Dolgu, simge ve metnin toplam kutusundan hesaplanır.
   - Durumda metin rengi değişiyorsa, metin rengiyle aynı dolgulu ya da çizgili simge de aynı renge geçer (`#buton:hover .simge { -fx-fill: ... }`).
8. **CheckBox ve RadioButton kutusunu JavaFX çizer.** Dolgu, tasarımdaki kutunun başladığı yerden (yoksa 0) başlar; sağ dolgu yok. Metin kutusundan hesaplanan dolgu metni kesiyordu.
9. **`image` rolü Region değildir.** `ImageView` boyutunu `fitWidth/fitHeight`'tan alır, şekil gibi yerleşir. Önceden `javafx.scene.control.ImageView` gibi var olmayan bir import ve `prefWidth` yazılıyordu, FXML yüklenmiyordu.

## Sonuçlar
- Kontroller test tasarımında 16 odaklanabilir kontrol, katmanları tersine dizilmiş bir board'da okuma sırasıyla Tab'la geziliyor; Shift+Tab ilkten sonuncuya dönüyor.
- Buton (Türkçe adlı durumlar), giriş, durum lambası ve anahtar varyantlarının her biri çalışan uygulamada tasarlanan renkleri veriyor.
- Variant örneğinde (açık örnek) hover, pressed ve focused renkleri tasarımla aynı. Odak varyantındaki 5 px'lik çizgi dolgu telafisiyle metni kaydırmıyor.
- Açık: durum geçişlerinde animasyon yok. Varyant efektleri durumda çizilmiyor. Simgenin iki yanda olduğu butonlar.
