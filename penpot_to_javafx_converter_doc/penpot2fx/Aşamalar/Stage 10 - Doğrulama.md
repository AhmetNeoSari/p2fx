---
durum: bitti
stage: 10
---
# Stage 10 - Doğrulama

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
`verify`, görsel karşılaştırma, rapor.

## Görevler
- [x] `p2fx verify`: derle, test, görsel karşılaştırma
  - derleme `mvn -B package`; testler surefire raporlarından sayılıyor
  - ekran denetim programı aracın içinde (`penpot2fx/java/ScreenCheck.java`), verify sırasında derleniyor
  - çıkış kodları: hata 1, eşik üstü / CSS uyarısı 2 (`--strict`)
- [x] `reference/<Ekran>.png` ile fark görseli
  - board adıyla da bulunuyor; tasarım verilirse Penpot'un board resmi referans oluyor
  - sonuç `verify/` klasöründe: resimler, fark resimleri, `verify-report.md`, `build.log`
- [x] Her ekran için örnek ViewModel testi (SPEC 10.1; JUnit 5, JavaFX'siz, bir kez yazılır)
- [x] `p2fx-report.md` tamamlanması: sıradaki işler tasarıma göre, verify komutu, eskimiş "Stage 5'te ele alınacak" notları düzeltildi
- [x] Kullanıcının yeni örneği `Yeni_Dosya.penpot` testlere girdi ([[Penpot dosya formatı]])

Kararlar → [[ADR-015 Doğrulama ve örnek testler]].

## Kabul ölçütleri
Tek komutla sonuç ve fark görselleri

## Sonuç
Kabul ölçütü gösterildi. Satış panosu, referans olarak Penpot'un board resmi:
```
$ p2fx verify sales-dashboard-example-template.penpot --out sales
Derleme: başarılı. Testler: 1 test, 0 başarısız.
  SalesLight: fark %1.52 (geçti)
Rapor: sales/verify/verify-report.md
```
`verify/` içeriği: `SalesLight.png`, `SalesLight-penpot.png`, `SalesLight-diff.png`, `verify-report.md`, `build.log`, `screens.log`. Süre ~10 sn.

Fark resmindeki kırmızılar yazı çizimi. Gerçek bir fark da görünüyor: "€90,200.00" bizde iki satıra kırılıyor (yazı tipi ölçüsü, Stage 6'dan kalan).

HMI (kullanıcının dosyası, 5 ekran `overrides` ile): derleme, 5 örnek test ve 5 ekran resmi tek komutla çıkıyor. Board resmi olmadığı için ekranlar referanssız çiziliyor.

Login testinde (`tests/test_verify.py`) adımlar:
1. referanssız çizim;
2. çizilen resim referans olunca %0;
3. board adıyla konan yanlış referans %100, `--strict` ile çıkış 2;
4. bozulan örnek test adıyla raporlanıyor, çıkış 1.

Maven 3.5.4 ile de derlenip testler geçiyor.

322 test (tam takım, yazı tipleriyle) ~213 sn. ruff, format ve mypy temiz.

## İlgili commit'ler
- `c651e71` feat(verify): p2fx verify ve her ekran için örnek ViewModel testi
- `bb36ba2` feat(report): sıradaki işler tasarıma göre, verify komutu raporda
