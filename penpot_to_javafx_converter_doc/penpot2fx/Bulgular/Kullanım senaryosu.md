---
durum: güncel
tarih: 2026-12-26
kaynak: kullanıcı
---
# Kullanım senaryosu

← [[00 Ana Sayfa]]

Kullanıcının 2026-12-26'da anlattığı hedef ekran (referans görsel henüz yok):

- **Durum göstergesi buton gibi görünür.** Bir sistemin durumunu renkle gösterir (ör. yeşil = açık, kırmızı = kapalı).
- **Komut ve geri bildirim döngüsü.** Yeşil butona basılır → backend'e `off` komutu gider → iş mantığı durumu günceller → yeni durum frontend'e bildirilir → buton kırmızı olur. Frontend durumu **kendisi değiştirmez**, backend'den gelen durumu gösterir.
- **Kaydırmalı anahtar (switch).** Sağa çek → off, sola çek → on. Aynı komut ve geri bildirim döngüsü.
- **Yüksek frekanslı veri.** Bazı değerler çok sık güncellenir.
- **Olay güdümlü veri.** Bazı değerler yalnızca bir olay olunca güncellenir.
- **Doğrudan girdi.** Bazı alanlara kullanıcı değer yazar.

## Kullanıcının öncelikleri
- Odak **frontend**: Penpot tasarımı → MVVM JavaFX frontend kodu. Backend aracın konusu değil.
- Kullanıcı üretilen frontend'i kendi backend'iyle birleştirecek. Üretilen proje yapısını **birebir kullanmayabilir**. Bu yüzden `frontend` + `contract` ikilisi tek başına alınıp kullanılabilmeli; birleşme noktası `contract` arayüzleri.
- Hedefte Docker istemiyor; yalnızca Python + taşınan wheel'ler (SPEC 9 ile aynı yol).

## Tasarıma etkisi
SPEC'teki sözleşme yalnızca istek → `CompletionStage` cevap. Backend'den frontend'e **itilen** veri (durum, akış) yok. Öneri: [[ADR-005 Canlı durum ve komut modeli]].
