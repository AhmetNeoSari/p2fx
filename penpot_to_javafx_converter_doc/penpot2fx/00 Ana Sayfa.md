---
durum: aktif
aktif_asama: 11
guncelleme: 2026-12-27
---
# penpot2fx

Penpot tasarımını (`.penpot`) MVVM mimarisinde Java 11 / JavaFX projesine dönüştüren komut satırı aracı. Ayrıntılar: repo kökündeki `SPEC.md`.

## Durum
- **Biten:** [[Stage 00 - Temel]] (`stage-0`), [[Stage 01 - Okuma]] (`stage-1`), [[Stage 02 - Anlam]] (`stage-2`), [[Stage 03 - İnce Dilim]] (`stage-3`), [[Stage 04 - Yeniden Üretim]] (`stage-4`), [[Stage 05 - Yerleşim]] (`stage-5`), [[Stage 06 - Stil]] (`stage-6`), [[Stage 07 - Kontroller]] (`stage-7`), [[Stage 08 - Gezinme]] (`stage-8`), [[Stage 09 - Veri]] (`stage-9`), [[Stage 10 - Doğrulama]] (`stage-10`)
- **Sıradaki:** [[Stage 11 - Taşıma]] (kullanıcının "devam" demesini bekliyor)
- **Ara iş (2026-12-27):** kullanıcının HMI tasarımı (`Yeni_Dosya_1.penpot`) denendi, araç düzeltmeleri yapıldı; iki açık konu → [[Kullanıcıdan Beklenenler]] #10, #11
- Üretilen proje artık gerçek tasarımla denenebilir: `p2fx generate tasarim.penpot --out proje`

## Bağlantılar
- [[01 Yol Haritası]]
- [[Kullanıcıdan Beklenenler]]
- [[Günlük]]
- Kararlar: [[ADR-001 Python seçimi]], [[ADR-002 Hedef ortam ve açık soruların cevapları]], [[ADR-003 Kurulum ve derleme arka ucu]], [[ADR-004 Kullanım hatası çıkış kodu]], [[ADR-005 Canlı durum ve komut modeli]], [[ADR-006 Okuyucu ve model tasarımı]], [[ADR-007 Anlam katmanı ve IR]], [[ADR-008 Üretilen proje düzeni ve sahiplik]], [[ADR-009 Yeniden üretim ve yeniden adlandırma]], [[ADR-010 Yerleşim eşlemesi]], [[ADR-011 Stil eşlemesi]], [[ADR-012 Kontroller ve durumlar]], [[ADR-013 Gezinme overlay ve include]], [[ADR-014 Veri koleksiyonlar]], [[ADR-015 Doğrulama ve örnek testler]]
- Bulgular: [[Geliştirme ortamı]], [[Kullanım senaryosu]], [[Penpot dosya formatı]], [[Penpot yerleşim davranışı]], [[JavaFX stil davranışı]], [[Penpot prototip davranışı]]
