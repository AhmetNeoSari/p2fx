---
durum: güncel
tarih: 2026-12-26
kaynak: Penpot develop kaynak kodu + üç açık örnek
---
# Penpot dosya formatı

← [[00 Ana Sayfa]] · [[Stage 01 - Okuma]]

SPEC Bölüm 2'yi doğrulayan ve tamamlayan bilgiler. Kaynak: Penpot `develop` dalı (Aralık 2026), `backend/src/app/binfile/v3.clj`, `common/src/app/common/files/shape_compact.cljc`, `page_chunks.cljc`. Kodda: `src/penpot2fx/reader/`.

## SPEC ile tutanlar
- Manifest `version` 1 / 2 / 3. Penpot'un okuyucusu sürüm 2 ve 3'ü "compact" sayıyor. Codec, sürümden değil girdi adının `.json.<codec>` son ekinden anlaşılıyor; tanınmayan codec hata.
- Sayfa parçaları `files/{f}/pages/{p}/chunks/{i}.json[.zstd]`, satır başına `[id, şekil]`. Sayfa girdisinde `chunks: n`.
- Aileler (`media`, `colors`, `components`, `typographies`, `thumbnails`): `files/{f}/{aile}.json` başlığı `{"chunks": n}` ve `{aile}/chunks/{i}.json[.zstd]`; parça yoksa başlık doğrudan haritanın kendisi.
- Eksik alan tablosu (SPEC 2.2) `compact-shape` / `expand-shape` ile birebir tutuyor.

## SPEC'te olmayanlar
- **Depolama nesneleri** compact düzende kökte `objects.json` (+ `objects/chunks/...`) olarak paketleniyor; ikili dosyalar yine `objects/{id}.{uzantı}`.
- **Küçük resim anahtarı** `etiket/sayfaId/boardId` (ör. `frame/…/…`). Sürüm 1'de yol `thumbnails/{etiket}/{sayfa}/{board}.json`.
- **`tokens-status.json`** ayrı bir girdi olabilir.
- **Manifest özelliği** `binfile/compact-v1` compact dışa aktarımda eklenir; okuyucu bunu düzen ayrıntısı sayıp modelden atıyor.
- **Path `content`** yeni sürümlerde komut listesi yerine **SVG yol metni** (`"M1,2L3,4C…Z"`) olarak yazılabiliyor (`PathData.toString`). Okuyucu ikisini de kabul eder; Stage 6'da SVGPath'e çevrilirken ikisi de desteklenmeli.
- **`selrect` en küçük 0,01:** `make-rect` genişlik ve yüksekliği 0,01'in altına indirmez; şeklin kendi `width`/`height` değeri 0 kalabilir.
- **Ek düşürülen alanlar:** `pageId` (sayfadan gelir), `componentPropertyReferences` (boşsa).
- **Kısıt varsayılanları** `parentId == frameId` ise left/top, değilse scale, kök altında yok. SPEC ile aynı, kaynakta doğrulandı.
- **Parça boyutları:** düz parça 5 MiB, zstd parça açılmış hâliyle 18 MiB. Penpot içe aktarıcısı metin girdisini 20 MiB ile sınırlıyor; bizim sınırımız 32 MiB.
- **Sayfa akışları (flows):** eski dosyalarda `options.flows`, yenilerde sayfanın kendisinde `flows`. Compact dışa aktarım `options`'ı atıyor. Okuyucu ikisini `Page.flows` altında birleştiriyor; arka plan rengi için de aynısı (`Page.background`).
- **Clojure eşitliği:** `(= 1 1.0)` yanlış. Compact yazıcı `opacity: 1.0` değerini varsayılan `1` saymaz, alan yazılı kalır. Sonuç değişmiyor, yalnızca bilgi.

## Format kaybı (Penpot'un kendisinde de var)
Birim dönüşümlü şekillerde compact düzen `points`'i yazmaz ve okurken `selrect`'ten standart köşe sırasıyla (sol üst, sağ üst, sağ alt, sol alt) yeniden kurar. Sürüm 1'de `points` başka köşeden başlayan şekiller bu sırayı kaybeder: köşeler aynı, sıra farklı. Üç örnekte toplam **2 path** (Prototype dosyası). **Kural:** araç birim dönüşümlü şekillerde `points` sırasına güvenmez, `selrect` kullanır.

## Örnek dosyalar
- Üçü de sürüm 1, `penpot/develop`, 2.10 ve 2.12 sürümlerinden.
- Tablodaki şekil sayıları sayfa başına bir **kök şekli de içerir** (Prototype dosyasında 7 sayfa = 7 kök).
- Satış panosu: 528 flex, 48 grid, 129 bileşen (40'ı silinmiş), 107 renk, 11 tipografi. SPEC tablosuyla tutuyor.
- **Board küçük resimleri tam çözünürlükte:** 1800x1340 board → 1800x1340 RGBA PNG. Görsel test için referans olarak kullanılabilir (bkz. [[Kullanıcıdan Beklenenler]]). Çekince: dosyanın son kaydedildiği andaki çizimi gösterir.
- Fontlar: Karla, Poppins, Work Sans, Plus Jakarta Sans, Trocchi, DM Sans, DM Mono. Paketle gelmiyor (SPEC 2.3 doğrulandı).
- Token dosyalarında set adları `/` içerir (`Toggle/Global`). Göndermeler etkin setler üzerinden çözülüyor; Variant dosyasında 787 etkin token, döngü ya da eksik gönderme yok.

## Bileşen varyantları (Stage 2)
- Varyant bileşen kaydı: `variantId` (aynı varyant kümesindeki bileşenlerde ortak) ve `variantProperties: [{"name": ..., "value": ...}]`. Bileşen adı küme adıdır (`Basic`), `path` grup yoludur.
- "Variant examples v1" örneğinde 365 varyant bileşen var. Özellik adları küçük harfli: `type` 242, `size` 175, `theme` 156, `state` 142 ... `state` değerleri Ek A kural 8'deki etkileşim durumlarıdır (default, hover, pressed, disabled, focus).
- Sonuç: ADR-005'teki `status` enum'u varyant değerlerinden çıkarılırken bu etkileşim durumları ayıklanır → [[ADR-007 Anlam katmanı ve IR]].
- Bileşen yolları katman adında ` / ` ile görünür (`Inputs / search`, `Buttons / toggle`): bunlar rol değildir.

## Şekil kimlikleri sayfa içinde benzersiz
- `sales-dashboard-example-template` dosyasında "Dashboard light mode" ve "Dashboard dark mode" sayfaları aynı şekil kimliklerini taşıyor (sayfa çoğaltılınca Penpot kimlikleri korur).
- Kimlik yalnızca `(sayfa, şekil)` çifti olarak benzersizdir. Analyzer atamaları ve lock dosyası bu çifte göre tutulur (Stage 3'te düzeltildi; önceki hâlde iki sayfadaki ekran aynı ada düşüyordu).

## Stil (Stage 6)
- **Döndürülmüş path içeriği zaten döndürülmüş saklanıyor.** `content` noktaları mutlak koordinatta ve dönüşüm uygulanmış. `selrect` dönmemiş kutu, `rotation` ve `transform` ayrıca duruyor. Çizerken `rotation` yeniden uygulanmamalı; görünen kutu `points` köşelerinin sınır kutusu. Satış panosundaki gösterge oku (126°) bununla doğrulandı.
- **Grubun `fills` alanı çizilmiyor.** Satış panosunda 232 grubun dolgusu var (çoğu `#000000`). Penpot bunları düzenleyici için tutuyor, grubu boyamıyor. Çizilince avatarlar siyah çıkıyordu.
- **SVG'den gelen path'ler** `svgAttrs` taşıyor: `fillRule: evenodd` (satış panosunda 436 path), `strokeLinecap`, `strokeLinejoin`. Simgelerin delikleri evenodd'a bağlı.
- **Çizgi uçları** `strokeCapStart` / `strokeCapEnd`: örneklerde `round` (18), `line-arrow` (9). Penpot'un ok işaretçisi çizgi kalınlığı biriminde.
- **Boolean şekiller:** `boolType` union / difference / intersection / exclude. Prototype örneğinde 7 union'ın `content`'i hesaplanmış; satış panosunda 25 boolean'ın `content`'i yok, sonuç alt şekillerden çıkarılmalı.
- **Maske:** `maskedGroup: true`, ilk alt şekil (çizim sırasında en altta) maske. Satış panosunda 33 maske (29 daire: avatarlar).
- **Görsel dolgu:** `fillImage.id`, dosyanın `media` kaydını gösteriyor. Kaydın `mediaId` alanı depolama nesnesi (asıl dosya), `thumbnailId` küçültülmüş hâli; ikisi aynı biçimde. Örneklerde PNG, JPEG ve **WebP**.
- **Metin parçaları** `fontFamily`, metin olarak `fontWeight` ("600"), `fontStyle`, metin olarak `lineHeight` ("1.2") ve `textTransform` taşıyor. Satış panosundaki büyük sayılar Karla 600.
- **Board resimleri** (`thumbnails`) `frame/<sayfa>/<board>` anahtarıyla, `mediaId` depolama nesnesine gidiyor. Satış panosunda 259 kayıt; Prototype'ta her ekranın resmi yok.


## Penpot 2.20 ve MCP ile yapılmış dosya (Stage 10)
Kullanıcının eklediği `samples/public/Yeni_Dosya.penpot` (denizcilik HMI operatör konsolu, SHA-256 `a46566a8`):
- `penpot/2.20.1-RC2`, düzen sürüm 1. 4098 şekil, 2 sayfa. Özellikler arasında `design-tokens/v1`, `variants/v1`, `fdata/path-data`.
- **Path şekillerinde `x`, `y`, `width`, `height` yok**; yalnızca `selrect`, `points` ve `content` var. `content` komut listesi değil, SVG path metni (`"M2143.75,384.25L..."`). Okuyucu ikisini de çözüyor; 420 simge doğru çiziliyor.
- **Board resmi yok:** 48 `thumbnails` kaydının hepsi bileşen resmi (`tag: component`), ekranlarınki yok. Satış panosunda ekran resimleri vardı. Bu dosyada görsel karşılaştırma için referansı kullanıcı Penpot'tan dışa aktarmalı.
- Katman adlarında `rol:kimlik` yok, ekranlar 1920x1080. 79 tıklanabilir öğe (`navigate`, `open-overlay`) rolsüz kalıyor. Hiçbir board'da flex/grid yok; ekranlar pencereyle büyümüyor.
- Yazı tipleri IBM Plex Sans (3094 parça) ve IBM Plex Mono (418).

## Yapay zekânın düzenlediği dosya (`Yeni_Dosya_1.penpot`)
- Board'lara flex verilmiş, ama çocukların çoğu `layoutItemAbsolute`: akış sırası ve gap bir şey söylemez, konum yalnızca kutulardan okunur. Akış sırası çizim sırasının tersi olduğundan üst üste gelenler `viewOrder` ister.
- Penpot bağlantısı olan her board'a akış (`flows`) açıyor, diyaloglara da; ilk akış başlangıç ekranı sayılamaz.
- Sayfa arşiv için çoğaltılmış; `overrides` anahtarı sayfa adıyla yazılmalı (`Sayfa/id:...`).
- `layoutItemZIndex` gerçekten kullanılıyor (`Yeni_Dosya_2.penpot`: tablo şeritleri -1, checkbox tiki 3). Yalnızca flex/grid çocuklarında geçerli; çizim sırasında katman sırasından önce gelir.
