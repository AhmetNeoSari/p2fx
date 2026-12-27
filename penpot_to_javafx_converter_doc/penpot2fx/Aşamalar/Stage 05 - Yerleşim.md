---
durum: bitti
stage: 5
---
# Stage 05 - Yerleşim

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Flex, grid, kısıtlar, boyutlandırma, kaydırma.

## Görevler
- [x] Flex → HBox/VBox/FlowPane, ters görsel sıra kuralı (Stage 1'den)
- [x] Grid → GridPane (fr yüzdeleri, Penpot yüzdesi, hücre hizası)
- [x] Kısıtlar → üretilen `ConstraintPane` (AnchorPane `center`/`scale` yapamadığı için)
- [x] Boyutlandırma fill/fix/auto, mutlak öğeler, kırpma, kaydırma (ScrollPane)
- [x] Üç pencere boyutunda konum testi
- [x] Stage 3'teki satış panosu denemesinden kalanlar (raporda Stage 5'e yazılı): flex `space-between` / `space-around` / `space-evenly` (şimdi başa yaslanıyor), `align-self`, dar sabit genişlikli metinlerin kırılması (`auto-width` metin sarmamalı)

## Kabul ölçütleri
Örnekler üç pencere boyutunda beklenen konumda

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). Kararlar → [[ADR-010 Yerleşim eşlemesi]]; ölçümler → [[Penpot yerleşim davranışı]].

**Ölçüm yöntemi:** `tests/java/LayoutDump` ekranı gerçek pencere gibi yerleştirir. `tests/layout_check.py` her şeklin kutusunu tasarımla karşılaştırır (1 px tolerans) ve her dalın ilk yanlış düğümünü "kök neden" sayar.

| Örnek / ekran | Başta | Sonda |
|---|---|---|
| Satış panosu `SalesLight` (1800×1340) | 432 şeklin %94'ü yanlış, 149 eksik | metin dışı 460 şeklin 16'sı (%3,5); 28 kök nedenin 22'si metin genişliği |
| Prototype `Light` | — | 0 sapma |
| Prototype `Home`, `Overlay` | — | kök neden 2-6: metin genişliği; kök içerik kadar uzayıp kayar |
| Variant `Buttons`, `Cards`, `Inputs` | — | kök neden 1-3: metin yüksekliği/genişliği |

Kalan sapmaların hemen hepsi yazı tipinden: tasarımın yazı tipleri (Poppins, Work Sans) makinede yok, yedek yazı tipi daha geniş → [[Stage 06 - Stil]].

**Testler:**
- `tests/test_layout.py` (java):
  - lab tasarımı 600×400, 900×600 ve 450×330'da analitik beklentiyle;
  - 100×100'de sabit parçalar korunuyor, pencere kayıyor;
  - satış panosu tasarım boyutunda metin dışı sapma %5'in altında.
- `tests/test_fxml_layout.py` (hızlı): boşluk bölgeleri, align-self sarmalayıcısı, grid yüzdeleri ve hücre hizası, ConstraintPane özellikleri, kırpma yalnızca taşmada, döndürülmüş öğe Group'ta, boş padding yok, yinelenen öznitelik yok.
- 242 test (~72 sn); ruff, ruff format, mypy temiz.

**Gösterilen:**
- Satış panosu üç boyutta görüntülendi:
  - 2400×1600'de `fill` parçalar uzuyor, sabit parçalar yerinde;
  - 1300×900'de kaydırma çubukları çıkıyor.
- Giriş ekranı 800×600'de: form genişliyor, içerik dikeyde ortalı.
- Variant ve Prototype örnekleri üretilip derlendi. İkinci üretim hiçbir dosyayı değiştirmedi (belirlenimci).

**Yolda bulunanlar:**
- Gizli ve mutlak konumlu öğede `managed` iki kez yazılıyor, FXML yüklenmiyordu. Stage 3'ten beri vardı, Prototype örneğinde ortaya çıktı → öznitelikler tekilleştirildi, testi var.
- `fr` izinde `min=0` içeriği üst üste bindiriyordu → izler içeriğin en küçük boyutuna saygı gösteriyor.
- Kök sabit boyutta bile içerik daha büyükse kaydırılıyor (Prototype `Home`): Penpot görüntüleyicisiyle aynı.

## İlgili commit'ler
- `8362dd1` feat(analyzer): grid hücre hizalaması
- `caf5883` feat(generators): Stage 5 yerleşim kuralları
- `588ab36` test(java): üç pencere boyutunda yerleşim ve satış panosu karşılaştırması
