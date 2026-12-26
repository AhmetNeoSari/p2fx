---
durum: aktif
---
# Günlük

← [[00 Ana Sayfa]]

## 2026-12-26
- SPEC okundu, ortam incelendi, Bölüm 13 soruları cevaplandı → [[ADR-002 Hedef ortam ve açık soruların cevapları]].
- JDK 11 (Temurin) `~/.local/opt` altına kuruldu; Maven önbellekten kullanılıyor. ROS `PYTHONPATH` tuzağı bulundu → [[Geliştirme ortamı]].
- [[Stage 00 - Temel]] bitti: `.venv`, sabit bağımlılıklar, `p2fx` iskeleti, 22 test, ruff ve mypy temiz. Etiket `stage-0`.
- Sıradaki: [[Stage 01 - Okuma]] (kullanıcının onayını bekliyor).
- Kullanıcı hedef senaryoyu anlattı → [[Kullanım senaryosu]]; canlı veri için öneri → [[ADR-005 Canlı durum ve komut modeli]]. Hedefte Java 11 var, Maven sürümü bilinmiyor, Docker istenmiyor. Maven geliştirme makinesinde PATH'e alındı.
- Kullanıcı: 30 Hz / 30 FPS yeterli; iş yerinde kurumsal Maven deposu var → `maven-repo/` taşınmayacak; hedef Maven sürümü bilinmiyor.
- Kullanıcı ADR-005'i bana bıraktı → kabul. [[Stage 01 - Okuma]] bitti (`stage-1`): üç düzen, eksik alanlar, token, `inspect`. Penpot kaynak kodundan format doğrulandı → [[Penpot dosya formatı]]. Board küçük resimleri görsel referans olarak kullanılabilir.
- [[Stage 02 - Anlam]] bitti (`stage-2`): ad kuralı, Java adları, satır numaralı `p2fx.yaml`, analyzer ve IR, `lint` (metin / prompt), `rules`, ADR-005 rolleri. Login kabul ölçütü CLI ile gösterildi. 184 test. Kararlar → [[ADR-007 Anlam katmanı ve IR]].
- Örnek dosyalardaki varyant özelliği küçük harfli `state` ve Ek A'daki etkileşim durumlarını taşıyor; status enum'una girmemeleri gerekti.
