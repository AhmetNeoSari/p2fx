---
durum: kabul
tarih: 2026-12-27
---
# ADR-014 Veri: tablolar, listeler, combo'lar

← [[00 Ana Sayfa]] · [[Stage 09 - Veri]]

## Bağlam
SPEC 3.1'de `table:`, `list:`, `combo:` rolleri ve `ObservableList<Row>`, SPEC 4'te `load`, `collections`, `types` var. Kabul ölçütü: "Mock tabloyu doldurur. Backend olmadan her durum gösterilebilir." Kullanıcı iki soruyu cevapladı:
- Tablo ve liste verisi: **ikisi de**. Ekran açılınca bir kez yüklenir (`load`, yeniden yükleme) ve backend satır değişikliği de iter (30 Hz'e kadar).
- Combo seçenekleri: **ikisi de**. Varsayılan backend'den gelir; sabit seçenekler katman adında `combo:mod {options=Otomatik|Manuel}` ya da yaml `options` ile verilir.

## Kararlar
1. **Tablo tasarımdan okunur.**
   - Alt satırlar y'ye göre sıralanır; ilki başlıktır. Başlıktaki metinler x'e göre kolon başlığı olur.
   - Alan adı `camel_case(başlık)`; olmazsa `column{i}`. Aynı adlar numaralanır.
   - Kolon genişliği bir sonraki başlık metninin başlangıcına kadar; son kolon tablonun kenarına kadar.
   - Veri hücresi x'i en yakın başlığın kolonuna girer.
   - Kolonlar hâlinde (yan yana çerçeveler) çizilmiş tablo çevrilerek okunur.
2. **Liste ilk satırı şablon alır.**
   - Şablon ayrı bir FXML olarak yazılır (`<Ekran><Liste>Row.fxml`, controller yok). Her hücre onu bir kez yükler, değerleri her öğede yazar (`ViewSupport.rowCells`). Satırın genişliği hücreye bağlıdır.
   - Alanlar `label:x` adlı metinlerden gelir; adsızsa `text1..n` (bilgi notuyla). Tek ve rolsüz metin varsa öğe `String` olur.
   - Satırların içindeki kontroller çizilir ama bağlanmaz: `row-control` uyarısı.
3. **Satır tipi.**
   - yaml `item` yoksa contract'ta String alanlı `<Ad>Row` sınıfı üretilir. Ad çakışırsa önce ekran adı eklenir, sonra numaralanır.
   - `item: Order` verilirse kolonlar tip alanlarına önce adla, sonra sırayla eşlenir; eşlenmeyen kolon `column-unknown` uyarısı alır.
4. **Örtük `load`.**
   - yaml'da `load` yoksa sabit olmayan her koleksiyon için load cevabına bir `List<item>` alanı girer.
   - `load` verilmişse koleksiyon `source` ile ya da aynı adla bağlanır. Olmayan kaynak ya da yanlış tip yaml hatasıdır. Doldurulmayan koleksiyon `collection-unfilled` bilgisini alır (kullanıcı kodu doldurabilir).
5. **Seçim.**
   - Her koleksiyonun ViewModel'de `<ad>Selection` özelliği var. Tabloda ve listede seçim modeline, combo'da `valueProperty`'ye bağlanır.
   - Combo seçimi ekranın eylem isteğine girer (`modeSelection.get()`). Sabit combo'da tasarımdaki değer seçenekler arasındaysa ilk seçimdir.
6. **Durumlar.**
   - ViewModel'de `loadRunningProperty()`, `loadErrorProperty()` ve `reload()` var.
   - Boş tablo ve liste durum metni gösterir: `Yükleniyor…`, `Kayıt yok`, `Yüklenemedi: …` (`messages.properties` içinde `rows.*`). Metin satır yazısı gibi, soluk; etiketin sınıfı `p2fx-placeholder`, pseudo-class'ları `:loading` ve `:failed`.
   - Mock anahtarları: `-Dapp.mock.delay` (yükleniyor), `-Dapp.mock.empty=load` (boş), `-Dapp.mock.fail=load` (hata).
7. **Mock örnek verisi tasarımdan gelir.**
   - Metinler alan tipine göre çözülür (`€1,250.50` → `new BigDecimal("1250.50")`, tarih, sayı, enum).
   - Tasarımda satır yoksa üç örnek satır üretilir.
8. **Canlı koleksiyonlar** (`collections.<ad>: { update: live, maxRate: N }`).
   - Contract'ta `ListChange<T>` var: `REPLACE_ALL`, `SET`, `ADD`, `REMOVE`. Dinleyicide `on<Ad>(ListChange<T>)` çağrılır.
   - Ön yüzde `ListFeed` değişiklikleri UI thread'inde sırayla, en fazla `maxRate` kez/sn **toplu** uygular. `Coalescer`'dan farkı, satır değişikliğini atmaz (atılan bir ADD listeyi bozar).
   - Ekrandan çıkınca bekleyen değişiklikler atılır. Liste dışına düşen indeks yok sayılır (liste o arada değişmiş olabilir).
   - Mock canlı listede saniyede 10 satır değiştirir. Load yoksa ilk satırları `REPLACE_ALL` ile verir.
   - Backend önce abone olunur, sonra load çağrılır. Load cevabı listeyi baştan kurar; daha önce gelen değişiklikler ezilir. Backend'in sırayı koruması gerekiyorsa load'u boş bırakıp `REPLACE_ALL` ile başlaması gerekir (raporda ve contract yorumunda yazıyor).
9. **JavaFX tablo ayarları** ([[JavaFX stil davranışı]]).
   - `CONSTRAINED_RESIZE_POLICY` kullanılmıyor. `ViewSupport.fitColumns` tasarım oranıyla, tam piksele aşağı yuvarlayarak dağıtıyor ve her yerleşimde yeniden ölçüyor.

## Sonuçlar
- Kullanıcıya bakan yeni yüz:
  - koleksiyonlu ekranda contract `load()`;
  - `*Row` sınıfları;
  - `<ad>Selection` özellikleri;
  - combo seçiminin istekte olması;
  - `{options=…}` bayrağı;
  - yaml `collections` anahtarları (`item` isteğe bağlı, `source`, `options`, `update`, `maxRate`);
  - `ListChange` / `ListFeed`, `reload()`, `loadErrorProperty()`.
- `progress:load` gibi adlar örtük `load` ile çakışabilir; test fikstüründe `progress:charge` oldu. Çakışma her zaman ad hatası olarak raporlanır.
