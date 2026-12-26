---
durum: bekliyor
stage: 11
---
# Stage 11 - Taşıma

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
`wheel/`, `maven-repo/`, `pack.py`, `setup_offline.sh`.

## Görevler
- [ ] `scripts/fetch_wheels.py` + glibc denetimi
- [ ] `scripts/pack.py`: boş yerel depoyla `maven-repo/` doldur, tek `tar.gz`, SHA-256
- [ ] JavaFX linux jar'ları ve `.so` glibc denetimi
- [ ] `scripts/setup_offline.sh`: root istemez, ön koşulları (python3.12, venv, ensurepip, JDK 11, gtk3) toplu denetler
- [ ] `maven-repo/` içinden `_remote.repositories` dosyalarını sil (yoksa çevrimdışı Maven, başka depo kimliğiyle inen eserleri reddedebilir)
- [ ] `offline-settings.xml`: `localRepository` taşınan `maven-repo/`'yu gösterir, `offline` açık. Hedefte `mvn -o -s offline-settings.xml ...`; kurumsal `settings.xml` karışmaz
- [ ] Üretilen projeyi burada Maven 3.5.4, 3.6.3 ve 3.9.9 ile çevrimdışı derle
- [ ] `KURULUM.md`: hedefte Maven nasıl kullanılır (adım adım)
- [ ] Maven arşivi: iş makinesinde Maven var, varsayılan olarak pakete girmez (bkz. [[ADR-002 Hedef ortam ve açık soruların cevapları]])
- [ ] Sınama: ağı kapalı temiz klasörde kurulum. Container yalnızca geliştirme makinesinde ve isteğe bağlı (hedefte Docker yok)

## Kabul ölçütleri
Ağ kapalıyken temiz klasörde kurulup proje üretir ve derler; bütün ikililer glibc 2.28 ile çalışır

## Sonuç
_Henüz başlamadı._

## İlgili commit'ler
_Yok._
