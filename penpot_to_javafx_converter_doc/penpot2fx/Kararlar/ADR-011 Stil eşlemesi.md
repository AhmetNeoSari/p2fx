---
durum: kabul
tarih: 2026-12-27
---
# ADR-011 Stil eşlemesi

← [[00 Ana Sayfa]] · [[Stage 06 - Stil]]

## Bağlam
SPEC 5.2, Penpot'un dolgu, kenarlık, gölge, metin, yazı tipi, görsel ve path çizimlerinin JavaFX'e çevrilmesini ister. Kabul ölçütü: CSS uyarısı sıfır, görsel fark eşiğin altında. JavaFX CSS'i tarayıcı CSS'inden dar. Bu ADR, aradaki farkın nasıl kapatıldığını toplar. Ölçümler [[JavaFX stil davranışı]] ve [[Penpot dosya formatı]] notlarında.

## Kararlar
1. **Yazı tipleri dosyadan okunur, aile adı dosyanın kendisinden alınır.**
   - Dosyalar `p2fx.yaml` yanındaki `fonts/` klasöründen (varsayılan) ya da `fonts:` listesinden gelir. Bu klasör yeni çıktı klasöründe de izinli.
   - `fonts.py`, TTF/OTF dosyasının `name` ve `OS/2` tablolarını okur. Yeni bağımlılık yok.
   - Penpot ağırlığına en yakın dosya seçilir, eşitlikte ağır olan. CSS'e dosyanın kendi bildirdiği aile yazılır ("Poppins Medium"); `bold` yalnızca ailenin Bold dosyası için. JavaFX bir aile içinde yalnızca Regular/Bold ayırır.
   - Dosyalar `frontend` kaynaklarına kopyalanır, `ViewFactory` açılışta `Fonts.load()` çağırır.
   - Eksik yazı tipi **bilgi** düzeyindedir, uyarı değil: hedef makinede kurulu olabilir. `--strict` bu yüzden düşmez. En yakın ağırlığa düşmek ve değişken (variable) yazı tipi uyarıdır.
2. **Satır yüksekliği Penpot kuralıyla.**
   - Penpot'un tek satırlık kutu yüksekliği `ceil(lineHeight × punto)`.
   - `ViewSupport.lineHeight` satır aralığını ve üst/alt dolguyu yazı tipinin gerçek ölçüsünden çalışma zamanında hesaplar. Ölçüm "Ag\nAg" ile "Ag" yüksekliği arasındaki farktır. Yazı tipi değişince yeniden hesaplanır.
3. **Karışık stilli metin TextFlow olur.** Her parça ayrı bir `Text`. Stil sınıfı `{sınıf}-{i}`, ileti anahtarı `...text.<hash>.<i>`. Tek stilli metin `Label` kalır, bağlama ve kısaltma bozulmaz. `textTransform` metne uygulanır, üstü çizili CSS'le (`.text`).
4. **Görseller pakete gömülür.**
   - PNG, JPEG, GIF ve BMP `frontend/.../images/<nesne>.<uzantı>` olarak kopyalanır. CSS'te `-fx-background-image` ile çizilir, en-boy kilidinde `cover`, yoksa `100% 100%`.
   - JavaFX'in açamadığı biçim (WebP) gri yer tutucu olur, uyarı ve çözüm ipucu verilir. Çözücü eklemek yeni bir bağımlılık demek; kullanıcıya soruldu ([[Kullanıcıdan Beklenenler]]).
   - Eski `image` şekilleri de görsel dolgu sayılır.
5. **İçeriği boş boolean şekiller çalışma zamanında hesaplanır.** Üretilen `BoolShape` sınıfı alt şekillerin dış hatlarından (SVGPath, Ellipse, Rectangle) `Shape.union/subtract/intersect` sonucunu çizer. Stil `.{sınıf} .p2fx-bool` kuralıyla verilir. Dış hattı hesaplanamayan alt şekil (grup) raporlanır.
6. **Maske kırpmadır.** Maske grubunun ilk alt şekli `clip` olur ve çizilmez. Saydam ya da gradyanlı (yumuşak) maske keskin kırpmaya dönüşür, raporlanır.
7. **Path çizimi.**
   - `svgAttrs.fillRule: evenodd` → `fillRule="EVEN_ODD"`.
   - Çizgi ucu (`round/square`) ve birleşimi CSS'le. JavaFX'te iki uç tek biçim alır.
   - `line-arrow` / `triangle-arrow` ok başı path'e eklenir: Penpot işaretçisi gibi uç noktadan 2,5 çizgi kalınlığı geri, 1,5 yana.
   - Kesikli çizgi `-fx-stroke-dash-array` (yaklaşık: kesik 4w/4w, nokta 1w/2w).
   - Döndürülmüş path'in içeriği Penpot'ta zaten döndürülmüş saklanır. Kutusu `points` köşelerinin sınır kutusu olur, ikinci kez döndürülmez.
8. **Grubun kendi dolgusu ve çizgisi çizilmez.** Penpot bunları düzenleyici için tutar, alt şekillere dağıtır, ama grubu boyamaz.
9. **Efektler.** Tek gölge CSS'te (`-fx-effect`) kalır. Birden çok gölge ya da katman bulanıklığı varsa FXML'e bir efekt zinciri yazılır: gölgeler `Blend` ile üst üste (ilk gölge üstte), bulanıklık hepsinin üstünde `GaussianBlur`. Yarıçap = 1,5 × Penpot değeri, çünkü Penpot sapmayı değerin yarısı alıyor. CSS `-fx-effect` FXML zincirini ezeceği için o düğümde CSS efekti yazılmaz.
10. **Kısıtla gerilen vektör şekil ölçeklenir.** `ConstraintPane` kutuyu tasarım kutusuna bölüp şekle bir `Scale` dönüşümü verir; en küçük boyutu 0 sayılır. Penpot çizgi kalınlığını korur, JavaFX ölçekler; bu fark raporlanır.
11. **CSS özellik listesi.** JavaFX bilinmeyen özelliği uyarı vermeden yok sayar. Bu yüzden `fxml.CSS_PROPERTIES` listesi dışındaki her özellik üretim sırasında hata verir. `-color-*` ve `-p2fx-*` değişken sayılır.
12. **CSS uyarısı sıfır, testle.** Java harness'i her çalıştırmada stderr'de `javafx.css.*`, `CssStyleHelper` ve `com.sun.javafx.css.*` kaynaklı günlük satırı arar; varsa test düşer. Bu yol bilerek bozuk CSS ile doğrulandı.
13. **Görsel karşılaştırma dosyadaki board resmiyle.**
    - Penpot her board'un tam çözünürlüklü resmini dosyada tutuyor. `LayoutDump -Dsnap` ile alınan görüntü `ImageDiff` ile karşılaştırılır: kanal farkı 48'den büyük piksel farklı sayılır.
    - Satış panosu: Poppins ile %1,5, yazı tipi olmadan %2,2. Eşik %3. Kalan fark yazı kenarlarının yumuşatması; görüntüyü 1 px kaydırmak farkı artırıyor.
    - Yazı tipi dosyaları repoda değil. `P2FX_TEST_FONTS=<klasör>` verilirse test onları gömerek çalışır.
14. **Rapor:** JavaFX'te karşılığı olmayan yaklaşıklıklar not aşaması 0 ile işaretlenir ve "JavaFX'te birebir karşılığı yok" olarak gösterilir. Sonraki bir aşamaya bırakılan notlar "Stage N'de ele alınacak" der; sayı eki sabit tablodan gelir.

## Sonuçlar
- Satış panosu tasarım boyutunda kutu karşılaştırmasında %2,3 sapma, piksel karşılaştırmasında %1,5 fark (Poppins ile). Kalan kutu sapmalarının kökü 5-6 yer: yazı tipi genişliği ve dosyadaki eski veri.
- Prototype örneğinde kalan farklar eksik yazı tipleri (DM Sans, Trocchi) ve WebP görseller.
- `p2fx rules` metni (SPEC'ten) tasarımcıya hâlâ maske ve çoklu gölgeden kaçınmasını söylüyor. SPEC bağlayıcı olduğu için değişmedi; tavsiye geçerli, çünkü maske keskin kırpma oluyor.
- Açık: WebP çözümü, grup içeren boolean alt şekilleri, harf aralığı, şekil içinde görsel dolgu.
