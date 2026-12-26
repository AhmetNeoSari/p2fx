---
durum: aktif
guncelleme: 2026-12-27
---
# Kullanıcıdan Beklenenler

← [[00 Ana Sayfa]]

| # | Ne | Neden | Gelene kadar varsayım | Durum |
|---|---|---|---|---|
| 3 | İş makinesinde `mvn -version` çıktısı (kullanıcı şu an bilmiyor) | Eklenti sürümlerini uyumlu seçmek ([[ADR-002 Hedef ortam ve açık soruların cevapları]]) | Maven 3.5.4 ile de çalışacak eklentiler | açık |
| 4 | İş yerinde `mvn dependency:get -Dartifact=org.openjfx:javafx-controls:17.0.21:jar:linux` başarılı mı? | Kurumsal deponun JavaFX'i sağladığını doğrulamak | Sağlıyor | açık: şimdi denenebilir |
| 5 | Kullanılacak font dosyaları (`fonts/`) | Font `.penpot` paketinde yok (SPEC 2.3) | Sistem fontuna düşülür, raporlanır | Stage 6'da |
| 6 | Ekran referans görselleri (`reference/<Ekran>.png`) | Görsel test (SPEC 10.1) | `.penpot` içindeki board küçük resimleri tam çözünürlükte geliyor ve referans olarak kullanılacak ([[Penpot dosya formatı]]). Kullanıcı resmi yalnızca küçük resim eskiyse ya da yoksa getirir | isteğe bağlı |
| 7 | İş makinesinde `gtk3` kurulu mu? | JavaFX GTK 3 ister (SPEC 9.1) | `setup_offline.sh` denetleyip söyler | Stage 11'de |

## Kapananlar
- ~~ADR-005 onayı~~ → kullanıcı kararı bana bıraktı; kabul edildi (2026-12-26).
- ~~Yüksek frekans~~ → 30 Hz / 30 FPS yeterli.
- ~~Kurumsal Maven deposu~~ → var; `maven-repo/` taşınmayacak.
- ~~Maven'ı geliştirme makinesinde PATH'e alma~~ → kullanıcı serbest bıraktı, `~/.local/bin/mvn` (2026-12-26).
- ~~Hedefteki Java sürümü~~ → 11.
- ~~Container ile sınama~~ → hedefte Docker istenmiyor; yalnızca Python yolu ([[ADR-002 Hedef ortam ve açık soruların cevapları]]).

## Gelmeyecek olanlar
- **İş yerinden gerçek `.penpot` dosyası:** çıkarılamıyor. Sürüm 2 / 3 düzeni yapay dosyayla sınanır.
