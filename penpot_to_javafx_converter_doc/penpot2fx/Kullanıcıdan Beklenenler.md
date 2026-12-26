---
durum: aktif
guncelleme: 2026-12-26
---
# Kullanıcıdan Beklenenler

← [[00 Ana Sayfa]]

| # | Ne | Neden | Gelene kadar varsayım | Durum |
|---|---|---|---|---|
| 1 | [[ADR-005 Canlı durum ve komut modeli]] onayı | Üretilen kodun kullanıcıya bakan biçimini değiştiriyor | Stage 1 bundan etkilenmez; Stage 2'den önce gerekli | açık |
| 3 | İş makinesinde `mvn -version` çıktısı (kullanıcı şu an bilmiyor) | Eklenti sürümlerini uyumlu seçmek ([[ADR-002 Hedef ortam ve açık soruların cevapları]]) | Maven 3.5.4 ile de çalışacak eklentiler | açık |
| 4 | İş yerinde `mvn dependency:get -Dartifact=org.openjfx:javafx-controls:17.0.21:jar:linux` başarılı mı? | Kurumsal deponun JavaFX'i sağladığını doğrulamak | Sağlıyor | Stage 3'ten sonra |
| 5 | Kullanılacak font dosyaları (`fonts/`) | Font `.penpot` paketinde yok (SPEC 2.3) | Sistem fontuna düşülür, raporlanır | Stage 6'da |
| 6 | Ekran referans görselleri (`reference/<Ekran>.png`) | Görsel test (SPEC 10.1) | Şu an yok. Stage 1'de `.penpot` içindeki küçük resimlerin (thumbnails) referans olarak kullanılıp kullanılamayacağına bakılacak; olmazsa görsel test atlanır | Stage 6 / 10'da |
| 7 | İş makinesinde `gtk3` kurulu mu? | JavaFX GTK 3 ister (SPEC 9.1) | `setup_offline.sh` denetleyip söyler | Stage 11'de |

## Kapananlar
- ~~Yüksek frekans~~ → 30 Hz / 30 FPS yeterli.
- ~~Kurumsal Maven deposu~~ → var; `maven-repo/` taşınmayacak.
- ~~Maven'ı geliştirme makinesinde PATH'e alma~~ → kullanıcı serbest bıraktı, `~/.local/bin/mvn` (2026-12-26).
- ~~Hedefteki Java sürümü~~ → 11.
- ~~Container ile sınama~~ → hedefte Docker istenmiyor; yalnızca Python yolu ([[ADR-002 Hedef ortam ve açık soruların cevapları]]).

## Gelmeyecek olanlar
- **İş yerinden gerçek `.penpot` dosyası:** çıkarılamıyor. Sürüm 2 / 3 düzeni yapay dosyayla sınanır.
