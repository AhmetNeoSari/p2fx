---
durum: kabul
tarih: 2026-12-26
---
# ADR-006 Okuyucu ve model tasarımı

## Karar
1. **Yapıya içerik karar verir:** Sayfa ve ailelerin düzeni, manifest sürümüne değil paketin gerçekte taşıdığı girdilere göre okunur. Manifest ile çelişki `layout-mismatch` uyarısı olarak raporlanır (SPEC: "dosya haklıdır"). Belirsiz durumlar ise hatadır: aynı veri iki biçimde gelirse, parça eksikse ya da bir anahtar iki parçada geçerse.
2. **Kanonik şekil biçimi:** Her düzende `expand_shape` uygulanır. `None` değerler atılır, varsayılanlar ve boş koleksiyonlar doldurulur, `growType` uydurulmaz. Böylece üç düzen aynı sözlüğü verir.
3. **Şekiller sözlük olarak kalır:** `Shape` yalnızca `data` sözlüğünü saran ince bir sınıftır. Bilinmeyen alanlar kendiliğinden korunur. pydantic şekillerde kullanılmaz, `p2fx.yaml` doğrulamasında (Stage 2) kullanılacak.
4. **Gezinme hep ağaç sırasıyla yapılır** (`Page.walk`), sözlük sırasıyla değil. Çıktı belirlenimci kalır.
5. **Test yazıcısı bağımsız:** `tests/penpot_factory.py`, Penpot'un compact yazıcısını okuyucudan bağımsız olarak taklit eder. Okuyucu kendi çıktısını doğrulamaz.
6. **Lint:** ruff `PLR0912/0913/0915/0917` (dal, argüman ve deyim sayısı kuralları) kapalı; ayrıştırıcıda gürültü üretiyorlardı.

## Sonuç
Gerçek bir sürüm 2 / 3 dosyası hiç gelmeyecek ([[ADR-002 Hedef ortam ve açık soruların cevapları]]). Güvence iki kaynaktan geliyor: Penpot kaynak kodunun okunması, ve üç gerçek örneğin taklit yazıcıyla çevrilip aynı modeli vermesi. Penpot yazıcısı değişirse ilk belirti büyük olasılıkla `PenpotFormatError` ya da `layout-mismatch` olur; kullanıcı mesajı getirebilir.
