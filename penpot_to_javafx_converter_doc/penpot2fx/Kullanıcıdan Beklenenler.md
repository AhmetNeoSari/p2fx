---
durum: aktif
guncelleme: 2026-12-26
---
# Kullanıcıdan Beklenenler

← [[00 Ana Sayfa]]

| # | Ne | Neden | Gelene kadar varsayım | Durum |
|---|---|---|---|---|
| 1 | Maven'ı PATH'e alma tercihi: A) `ln -s ~/.m2/wrapper/dists/apache-maven-3.9.9/3477a4f1/apache-maven-3.9.9/bin/mvn ~/.local/bin/mvn` ya da B) `sudo apt install maven` | Stage 3'ten itibaren üretilen proje `mvn` ile derlenecek | Testler önbellekteki Maven 3.9.9'u tam yoluyla çağırır | açık |
| 2 | Kullanılacak font dosyaları (`fonts/`) | Font `.penpot` paketinde yok (SPEC 2.3) | Sistem fontuna düşülür, raporlanır | Stage 6'da |
| 3 | Ekran referans görselleri (`reference/<Ekran>.png`) | Görsel test (SPEC 10.1) | Görsel test atlanır | Stage 6 / 10'da |
| 4 | İş makinesinde `gtk3` kurulu mu? | JavaFX GTK 3 ister (SPEC 9.1) | `setup_offline.sh` denetleyip söyler | Stage 11'de |
| 5 | İş makinesindeki JDK 11 ve Maven'ın tam sürümleri (`java -version`, `mvn -version`) | Maven eklenti sürümlerini uyumlu seçmek için | JDK 11 + Maven ≥ 3.6.3 | Stage 11'den önce |
| 6 | RHEL 8 uyumlu, ağı kapalı container'da sınama olanağı (docker/podman) | SPEC 9.4 | Bu makinede container denenmedi | Stage 11'de |

## Gelmeyecek olanlar
- **İş yerinden gerçek `.penpot` dosyası:** çıkarılamıyor ([[ADR-002 Hedef ortam ve açık soruların cevapları]]). Sürüm 2 / 3 düzeni yapay dosyayla sınanır.
