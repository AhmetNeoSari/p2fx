---
durum: aktif
guncelleme: 2026-12-27
---
# Kullanıcıdan Beklenenler

← [[00 Ana Sayfa]]

| # | Ne | Neden | Gelene kadar varsayım | Durum |
|---|---|---|---|---|
| 3 | İş makinesinde `mvn -version` çıktısı (kullanıcı şu an bilmiyor) | Eklenti sürümlerini uyumlu seçmek ([[ADR-002 Hedef ortam ve açık soruların cevapları]]) | Maven 3.5.4 ile de çalışacak eklentiler | açık |
| 4 | İş yerinde `mvn dependency:get -Dartifact=org.openjfx:javafx-controls:17.0.21:jar:linux` ve `mvn dependency:get -Dartifact=org.junit.jupiter:junit-jupiter:5.10.2` başarılı mı? | Kurumsal deponun JavaFX'i ve örnek testlerin JUnit'ini sağladığını doğrulamak ([[ADR-015 Doğrulama ve örnek testler]]) | Sağlıyor | açık: şimdi denenebilir |
| 5 | Tasarımların statik TTF/OTF yazı tipi dosyaları (`p2fx.yaml` yanındaki `fonts/` klasörüne). Örneklerde: Poppins, Karla (600-800, statik; Google Fonts yalnızca değişken veriyor), Work Sans, DM Sans, Trocchi; HMI'de IBM Plex Sans ve IBM Plex Mono (500, 600). İş yerindeki tasarımların yazı tipleri ayrıca | Yazı tipi `.penpot` paketinde yok (SPEC 2.3). JavaFX değişken yazı tipinin yalnızca varsayılan ağırlığını gösteriyor | Sistem yazı tipine düşülür, raporlanır (bilgi) | açık: araç hazır |
| 6 | Ekran referans görselleri: Penpot'ta board'u PNG dışa aktarıp projede `reference/<Ekran>.png` ya da `reference/<Board adı>.png` | `p2fx verify` görsel karşılaştırması (SPEC 10.1) | Satış panosunda `.penpot` içindeki board resmi kullanılıyor (`p2fx verify tasarim.penpot --out ...`). **Yeni_Dosya (HMI) board resmi saklamıyor**, ekranlar referanssız çiziliyor | isteğe bağlı: araç hazır |
| 8 | WebP görseller için karar: (a) görselleri Penpot'ta PNG/JPEG olarak yeniden yükleyin, ya da (b) araca Pillow eklensin (yeni bağımlılık, ~4,5 MB wheel), WebP üretim sırasında PNG'ye çevrilsin | JavaFX WebP açamıyor ([[JavaFX stil davranışı]]) | Gri yer tutucu, uyarı ve ipucu | açık |
| 7 | İş makinesinde `gtk3` kurulu mu? | JavaFX GTK 3 ister (SPEC 9.1) | `setup_offline.sh` denetleyip söyler | Stage 11'de |
| 10 | `Yeni_Dosya_1.penpot` tasarımında kalan 10 lint hatası ve tablo / iç içe kontrol uyarıları | Hata varken `generate` yazmıyor | `p2fx.yaml` `overrides` ile geçici adlar | açık |
| 11 | Karar: `status` / `switch` varyantlarında duruma göre değişen yazı ve iç parçalar da çevrilsin mi? | Şimdi yalnızca zemin, kenarlık, yazı rengi değişiyor; `FAULT` hapı "ONLINE" yazmaya devam eder | `state-content` uyarısı ([[ADR-012 Kontroller ve durumlar]]) | açık |

## Kapananlar
- ~~#9 Ayrı pencere isteyen diyaloglar~~ → var; `p2fx.yaml` `screens: <Dialog>: { window: modal | modeless }` eklendi ([[ADR-013 Gezinme overlay ve include]], 2026-12-27).
- ~~ADR-005 onayı~~ → kullanıcı kararı bana bıraktı; kabul edildi (2026-12-26).
- ~~Yüksek frekans~~ → 30 Hz / 30 FPS yeterli.
- ~~Kurumsal Maven deposu~~ → var; `maven-repo/` taşınmayacak.
- ~~Maven'ı geliştirme makinesinde PATH'e alma~~ → kullanıcı serbest bıraktı, `~/.local/bin/mvn` (2026-12-26).
- ~~Hedefteki Java sürümü~~ → 11.
- ~~Container ile sınama~~ → hedefte Docker istenmiyor; yalnızca Python yolu ([[ADR-002 Hedef ortam ve açık soruların cevapları]]).

## Gelmeyecek olanlar
- **İş yerinden gerçek `.penpot` dosyası:** çıkarılamıyor. Sürüm 2 / 3 düzeni yapay dosyayla sınanır.
