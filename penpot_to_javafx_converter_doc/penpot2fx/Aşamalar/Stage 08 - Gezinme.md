---
durum: bitti
stage: 8
---
# Stage 08 - Gezinme

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
`Navigator`, diyalog, `include`.

## Görevler
- [x] `Screen` enum, `Navigator` (Stage 3'ten); `Overlay` sınıfı, `openDialog(Screen, Overlay)`, `toggleDialog`, `closeDialog(Screen)`
- [x] navigate / prev-screen / open-overlay / toggle-overlay / close-overlay / open-url
- [x] Overlay konumu Penpot kuralıyla (manual, center, köşeler; referans düğüm), karartma, dışarı tıklayınca kapanma, modal Tab
- [x] `dialog` aynı pencerede; `include` → `fx:include` parçası, paylaşılan ViewModel
- [x] Geçiş animasyonlarını raporla (`animation-ignored`)
- [x] `overrides` için `Sayfa/id:<kimlik>` (kopya sayfalar)
- [x] Ayrı pencere seçeneği: `screens: <Dialog>: { window: modal | modeless }` (kullanıcı isteği, etiketten sonra)

## Kabul ölçütleri
Prototip bağları uygulamada çalışır

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). Kararlar → [[ADR-013 Gezinme overlay ve include]]. Öğrenilenler → [[Penpot prototip davranışı]].

**Gezinme tasarımı** (`tests/penpot_factory.py::build_navigation`):
- Home'da sağa kısıtlı `openMenu` (manual overlay), `filters` (ortada, karartılmış), panel köşesine `help` (toggle), `details` (navigate) ve `site` (URL) var.
- Details'te `back` var.
- Menu'de hedefsiz `close` ve overlay içinden `goDetails` var.

Çalışan uygulamada (`tests/java/NavigationCheck.java`):

```
BOX MENU 300.0 56.0 160.0 120.0        ← openMenu (360,16) + (−60, 40)
FOCUS close goDetails close goDetails close   ← Tab menüde kalıyor
SCREEN HOME DIALOGS                     ← dışarı tıklama kapattı
BOX MENU 620.0 56.0 ...                 ← pencere 800 genişlikte: buton da menü de kaydı
BOX FILTERS 140.0 110.0 200.0 140.0     ← pencerenin ortası
DIM FILTERS 0,0,0,0.20                  ← Penpot karartması; dışarı tıklama kapatmıyor
BOX TIP 200.0 120.0 120.0 60.0          ← panelin sağ üst köşesi; modal değil, aynı buton kapatıyor
SCREEN DETAILS → SCREEN HOME            ← navigate, back
URL https://example.com/
SCREEN DETAILS DIALOGS                  ← overlay içinden navigate overlay'i kapattı
```

**Include** (`build_parts`, `tests/java/PartsCheck.java`):
- `include:Sidebar` Home'da flex satırda, Settings'te yerleşimsiz. İki ekranda da pencere yüksekliğine uzuyor.
- Parçadaki butonla ekran değişiyor.
- Parçadaki toggle Home'da seçilince Settings'te de seçili görünüyor: tek ViewModel.
- Ekran görüntüsünde parçanın stilleri yüklü.

**Gerçek örnekler:**
- Satış panosu, `p2fx.yaml` `overrides` ile:
  - bildirim butonu bildirim panelini ekranın sağ kenarına açıyor (x = 1359), %20 karartmalı;
  - kenar çubuğu genişletilmiş menüyü kenar çubuğunun üstüne açıyor, karartmasız;
  - menüdeki logo menüyü kapatıyor.

  Görüntüler gözle denetlendi. Konumlar `test_sales_overlays_sit_where_penpot_puts_them` ile testli.
- Prototype "Example: Overlay": filtre overlay'i butonun ortasına göre, karartmalı açılıyor. İçerik 6 px taşıyor ve kaydırma çubuğu çıkıyor; neden eksik DM Sans yazı tipi.

**Testler:**
- `tests/test_navigation.py`:
  - overlay yerleşimleri, iç içe board'da manual referans, kontrol parçasında referans;
  - animasyon raporu; satış örneği konumları;
  - parçanın kurulması, farklı kopya uyarısı, ad çakışması, FXML/enum/ViewFactory/rapor, `p2fx diff` kararlılığı;
  - iki Java testi.
- `tests/test_analyzer.py`: kopya sayfada `Sayfa/id:` anahtarı.
- 292 test (~95 sn); ruff, ruff format, mypy temiz.

**Yolda bulunanlar:**
- Penpot'ta arka plan katmanı her overlay'de yok. İlk sürümde her overlay modaldı ve toggle bağı açtığı overlay'i kapatamıyordu.
- Overlay açılınca odak içeri girmiyordu: `ScrollPane` içeriği kaplama (skin) kurulana kadar sahnede değil.
- `id:` overrides anahtarı satış örneğinde iki sayfaya uyuyordu (kopya sayfa).

**Açık kalanlar:**
- Animasyonlar; hover ve gecikme olayları.
- Overlay açıkken ekran kaydırılırsa overlay bir sonraki yerleşim geçişine kadar kaymaz.

## İlgili commit'ler
- `996fbd8` feat(generators): Stage 8 overlay'ler — konum, karartma, dışarı tıklama, toggle
- `e13686e` feat(generators): Stage 8 include parçaları (fx:include)
- `bae6aa0` feat(generators): dialog'lar için ayrı pencere seçeneği (p2fx.yaml window). Kullanıcı "ayrı pencerede açılması gereken diyaloglar var" dedi; `stage-8` etiketinden sonra geldi, etiket yerinde kaldı.

**Ayrı pencere** (`tests/java/WindowCheck.java`, pencere göstermeden):
```
WINDOW FILTERS Filters WINDOW_MODAL owner 200x140   ← kendi penceresi, ana pencereye bağlı
BOX apply 16.0 80.0 100.0 32.0                      ← board'daki yeri, pencerenin içinde
HIDDEN FILTERS                                      ← apply (close-overlay) pencereyi kapattı
WINDOW TIP Tip NONE owner 120x60 → HIDDEN TIP       ← modeless, aynı butonla toggle
SCREEN DETAILS DIALOGS TIP                          ← ekran değişti: modal kapandı, modeless kaldı
HIDDEN TIP                                          ← pencerenin kapatma düğmesi
SCREEN HOME DIALOGS MENU OVERLAYS 1                 ← öteki dialog'lar ekranın üstünde
```
296 test (~105 sn); ruff, mypy temiz.
