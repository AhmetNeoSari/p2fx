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
| 5 | Tasarımların statik TTF/OTF yazı tipi dosyaları (`p2fx.yaml` yanındaki `fonts/` klasörüne). Örneklerde: Poppins, Karla (600-800, statik; Google Fonts yalnızca değişken veriyor), Work Sans, DM Sans, Trocchi. İş yerindeki tasarımların yazı tipleri ayrıca | Yazı tipi `.penpot` paketinde yok (SPEC 2.3). JavaFX değişken yazı tipinin yalnızca varsayılan ağırlığını gösteriyor | Sistem yazı tipine düşülür, raporlanır (bilgi) | açık: araç hazır |
| 6 | Ekran referans görselleri (`reference/<Ekran>.png`) | Görsel test (SPEC 10.1) | `.penpot` içindeki board küçük resimleri tam çözünürlükte geliyor ve referans olarak kullanılacak ([[Penpot dosya formatı]]). Kullanıcı resmi yalnızca küçük resim eskiyse ya da yoksa getirir | isteğe bağlı |
| 8 | WebP görseller için karar: (a) görselleri Penpot'ta PNG/JPEG olarak yeniden yükleyin, ya da (b) araca Pillow eklensin (yeni bağımlılık, ~4,5 MB wheel), WebP üretim sırasında PNG'ye çevrilsin | JavaFX WebP açamıyor ([[JavaFX stil davranışı]]) | Gri yer tutucu, uyarı ve ipucu | açık |
| 9 | Diyaloglar (overlay'ler) Penpot'taki gibi aynı pencerede, ekranın üstünde açılıyor. Ayrı pencere isteyen diyalog var mı? | Stage 8'de ayrı pencereden aynı pencereye geçildi ([[ADR-013 Gezinme overlay ve include]]) | Aynı pencere; istenirse `p2fx.yaml` ile seçenek eklenir | açık: onay |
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
