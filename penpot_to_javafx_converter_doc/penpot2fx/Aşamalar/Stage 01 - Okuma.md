---
durum: tamam
stage: 1
---
# Stage 01 - Okuma

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Üç düzen, eksik alanlar, `inspect`.

## Görevler
- [x] Güvenli ZIP okuyucu: `extractall` yok; yol taşması, dosya sayısı, açılmış boyut sınırı
- [x] Eski ikili biçimi (`01 0b 1a 86 50 63`) algıla, açık hata ver
- [x] `manifest.json` → sürüm 1 / 2 / 3 ayrımı; tanınmayan sıkıştırma uzantısında açık hata
- [x] Sürüm 1: şekil başına JSON
- [x] Sürüm 2: JSONL parçalar (`chunks/{i}.json`), sayfa içi gömülü şekiller
- [x] Sürüm 3: zstd parçalar
- [x] `components`, `colors`, `typographies`, `media`, `thumbnails`, kök `objects` paketlerini aç
- [x] Eksik alanları geri doldur (SPEC 2.2 tablosu; `growType` doldurulmaz)
- [x] Model: bilinmeyen alanları koru, bilinmeyen değerde uyar
- [x] Çok dosyalı paket, `componentFile`, `--file`
- [x] Token okuma (DTCG), gönderme çözümü, döngü yakalama
- [x] Test yardımcısı: aynı tasarımı 1/2/3 düzeninde üreten küçük `.penpot` üreticisi
- [x] `p2fx inspect`: sayfa, ekran, şekil sayısı, token özeti
- [x] Üç açık örnekle şekil sayısı testi (3211 / 657 / 1484)
- [x] Bulgular: gerçek dosyada SPEC ile çelişen her şey → [[Penpot dosya formatı]]
- [x] Bileşeni `componentFile` ile doğru dosyada bul (`Package.find_component`)
- [x] Board küçük resimlerinin görsel referans olarak kullanılabilirliği → [[Penpot dosya formatı]]

## Kabul ölçütleri
Aynı tasarımın üç düzeni aynı modeli verir. Üç açık örnek dosya hatasız okunur, şekil sayıları tabloyla tutar.

## Sonuç
Kabul ölçütü çalıştırılarak gösterildi (2026-12-26):

- `pytest tests/test_layouts.py`: Yapay tasarım altı düzen varyantında aynı modeli veriyor (sürüm 2/3, küçük parçalar, sayfa içi şekiller, parçasız aileler). **Üç açık örnek** sürüm 2 ve 3'e çevrilip aynı modeli veriyor (6 test).
- `p2fx inspect` üç örnekte uyarısız: 657 / 3211 / 1484 şekil; tabloyla tutuyor. Satış panosunda 528 flex, 48 grid, 129 bileşen.
- Toplam 75 test; ruff ve mypy (strict) temiz. Tam takım yaklaşık 10 sn; `-m "not slow"` ile yaklaşık 1 sn.

Kararlar: [[ADR-006 Okuyucu ve model tasarımı]]. Bulgular: [[Penpot dosya formatı]].

"Bilinmeyen değerde uyar" maddesi şimdilik yalnızca şekil tipleri için var. Yerleşim, etkileşim ve stil değerlerinin denetimi, bu değerleri yorumlayan analyzer'a (Stage 2) bırakıldı.

## İlgili commit'ler
- `feat(reader): üç .penpot düzeni, eksik alan doldurma ve token kitaplığı`
- `feat(cli): inspect komutu`
- Etiket `stage-1`
