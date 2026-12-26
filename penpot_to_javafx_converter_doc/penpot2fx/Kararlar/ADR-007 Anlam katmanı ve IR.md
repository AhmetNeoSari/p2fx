---
durum: kabul
tarih: 2026-12-26
---
# ADR-007 Anlam katmanı ve IR

← [[00 Ana Sayfa]] · [[Stage 02 - Anlam]]

## Bağlam
SPEC 3 tasarımdan anlam çıkarmayı, SPEC 8 generator'ların yalnızca IR görmesini ister. Bu ADR, Stage 2'de verilen iç kararları toplar. Kullanıcıya bakan kod biçimi burada **belirlenmez**; o Stage 3'te sorulur.

## Kararlar
1. **Akış:** `model` → `analyzer` (`analyzer/core.py` anlam, `analyzer/convert.py` stil/yerleşim/metin dönüşümü) → `ir.Design`. IR, dondurulmuş dataclass ve tuple'lardan oluşur; iki çalıştırmanın IR'ı `==` ile karşılaştırılabilir (belirlenimcilik testi).
2. **Rol önceliği:** `overrides` > katman adı > bileşen adı. Tahmin (ayrı dikdörtgen + metin) yalnızca `lint` bilgisi olarak raporlanır.
3. **Metin katmanı:** adı içeriğine eşitse rol sayılmaz (Penpot metni içeriğiyle adlandırır: `Colophon: Font: ...`).
4. **`overrides` anahtarı:** `id:<uuid>`, `Sayfa/Board`, `EkranAdı/Katman` (ekran kimliği, PascalCase hâli ya da board adı) veya yalın katman adı. Sıfır eşleşme ya da birden çok eşleşme satır numaralı hatadır; adaylar kimlikleriyle listelenir.
5. **Ekran:** sayfanın en üst seviyesindeki `screen`/`dialog` board'u. İç içe ekran uyarıdır, ekran sayılmaz. Aynı adlı iki ekranın **ikisi de** üretimden çıkarılır ve hata verilir (biri sessizce seçilmez).
6. **Çocuk sırası:** flex ve grid kapsayıcılarda IR çocukları yerleşim sırasındadır (Penpot'un ters `shapes` sırası geri çevrilir), diğerlerinde boyama sırasındadır.
7. **Varsayılan istek alanları:** en yakın `form`'daki, yoksa ekrandaki **giriş** alanları. `label`, `progress`, `image` çıktıdır, isteğe girmez. `password` alanları `sensitive` işaretlidir (log ve `toString` dışında tutulacak).
8. **ADR-005 uygulaması:**
   - `status`: enum tipi, bileşenin `State`/`Status`/`Durum` varyant değerlerinden çıkar. Ek A kural 8'deki etkileşim durumları (Default, Hover, Pressed, Disabled, Focus) enum'a girmez; bunlar pseudo-class olacak. Varyant yoksa `enum[ON, OFF]`.
   - `switch`: varsayılan tip `boolean`, komutun isteği `value`.
   - `{clickable}` bayraklı ya da yaml'da eylemi olan `status` komut gönderir.
   - `label` yalnızca yaml `state` altında adı geçerse canlı değerdir.
   - IR'daki eylem adları (`pressPump`, `requestValve`) **geçicidir**; kullanıcıya bakan adlar Stage 3'te sorulur.
9. **Tanılama:** her kayıtta `hint` (ne yapılmalı), `shape_id` ve `penpot` (Penpot'ta düzeltilebilir mi) var. `lint --format prompt` yalnızca `penpot=True` olanları verir; `p2fx.yaml` hataları kullanıcıya aittir.
10. **Bilinmeyen değerler** (`layoutFlexDir: diagonal` gibi) `value-unknown` uyarısı ve güvenli varsayılanla devam eder; çökme yok.
11. **`/` ile yazılmış yakın adlar** (`Inputs / search`) Penpot bileşen yoludur: yalnızca rol adı birebir tutarsa bilgi düzeyinde öneri verilir. `:` ile yazılmış yakın adlar uyarıdır.
12. **YAML güvenliği:** `SafeLoader` ile compose; standart dışı etiket (`!!python/object` gibi) satır numaralı hatadır, sessizce yok sayılmaz.
13. **Örnek `p2fx.yaml`:** yalnızca dosya yoksa yazılacak. Eylemlerin `kind` değeri açık, istek alanları ve `state` yorum satırı olarak yazılır; böylece tasarım değişince varsayılanlar yaml'da donmaz. Test: örnek geri okunduğunda aynı IR çıkar.
