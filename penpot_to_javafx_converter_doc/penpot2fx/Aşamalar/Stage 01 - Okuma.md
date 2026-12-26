---
durum: bekliyor
stage: 1
---
# Stage 01 - Okuma

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Üç düzen, eksik alanlar, `inspect`.

## Görevler
- [ ] Güvenli ZIP okuyucu: `extractall` yok; yol taşması, dosya sayısı, açılmış boyut sınırı
- [ ] Eski ikili biçimi (`01 0b 1a 86 50 63`) algıla, açık hata ver
- [ ] `manifest.json` → sürüm 1 / 2 / 3 ayrımı; tanınmayan sıkıştırma uzantısında açık hata
- [ ] Sürüm 1: şekil başına JSON
- [ ] Sürüm 2: JSONL parçalar (`chunks/{i}.json`), sayfa içi gömülü şekiller
- [ ] Sürüm 3: zstd parçalar
- [ ] `components`, `colors`, `typographies`, `media`, `thumbnails`, kök `objects` paketlerini aç
- [ ] Eksik alanları geri doldur (SPEC 2.2 tablosu; `growType` doldurulmaz)
- [ ] Model: bilinmeyen alanları koru, bilinmeyen değerde uyar
- [ ] Çok dosyalı paket, `componentFile`, `--file`
- [ ] Token okuma (DTCG), gönderme çözümü, döngü yakalama
- [ ] Test yardımcısı: aynı tasarımı 1/2/3 düzeninde üreten küçük `.penpot` üreticisi
- [ ] `p2fx inspect`: sayfa, ekran, şekil sayısı, token özeti
- [ ] Üç açık örnekle şekil sayısı testi (3211 / 657 / 1484)
- [ ] Bulgular: gerçek dosyada SPEC ile çelişen her şey

## Kabul ölçütleri
Aynı tasarımın üç düzeni aynı modeli verir. Üç açık örnek dosya hatasız okunur, şekil sayıları tabloyla tutar.

## Sonuç
_Henüz başlamadı._

## İlgili commit'ler
_Yok._
