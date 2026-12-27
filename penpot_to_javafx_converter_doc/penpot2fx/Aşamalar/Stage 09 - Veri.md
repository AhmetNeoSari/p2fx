---
durum: bitti
stage: 9
---
# Stage 09 - Veri

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Tablo, liste, `load`, yükleniyor / boş / hata durumları.

## Görevler
- [x] table / list / combo + `ObservableList<Row>`
  - tablo: başlık satırından kolonlar ve oranlı genişlikler; kolonlar hâlinde çizilmiş tablo da okunur
  - liste: ilk satır şablon, ayrı FXML; satır içi kontroller çizilir, bağlanmaz
  - combo: `{options=A|B}` ya da yaml `options` ile sabit, yoksa backend'den; seçim istekte
- [x] `load`, `collections`, `types`
  - yaml `item` yoksa `<Ad>Row`; yaml'da load yoksa örtük load; `source` ile bağlama
  - `<ad>Selection` özellikleri
- [x] Yükleniyor / boş / hata durumları: `reload()`, `loadErrorProperty()`, tablo/liste durum metinleri, `-Dapp.mock.empty=load`
- [x] Mock örnek veriyi tasarım metinlerinden al (`€1,250.50` → `BigDecimal 1250.50`)
- [x] Canlı tablo ve listeler (kullanıcı isteği): `update: live`, `ListChange`, `ListFeed` (sırayla, toplu, en fazla maxRate)

Kararlar → [[ADR-014 Veri koleksiyonlar]]. JavaFX tablo bulguları → [[JavaFX stil davranışı]].

## Kabul ölçütleri
Mock tabloyu doldurur. Backend olmadan her durum gösterilebilir.

## Sonuç
Kabul ölçütü çalışan uygulamada gösterildi (`tests/java/DataCheck.java`, `tests/test_data.py`).

Mock tabloyu tasarımın satırlarıyla dolduruyor:
```
LOADING true
TABLE 3 | Müşteri | Tutar | Durum
ROW Ayşe Yılmaz | €1,250.50 | Açık
ROW Mehmet Demir | €980 | Kapalı
ROW Can Öz | €12,400 | Açık
LIST 2 | 0:Satış uyarısı,Hedefin %75'i / 1:Stok uyarısı,Vana 3 düşük
COMBO mode Otomatik|Manuel = Otomatik
COMBO city Ankara = null
REQUEST Manuel Ankara
SELECTED 1
```

Her durum backend olmadan gösteriliyor:
- yükleniyor: `-Dapp.mock.delay`;
- boş: `-Dapp.mock.empty=load` → `Kayıt yok`;
- hata: `-Dapp.mock.fail=load` → `Yüklenemedi: Mock failure: Orders.load (-Dapp.mock.fail)`, `:failed`;
- hatadan sonra `reload()` satırları getiriyor (`RELOADED 3 2 error=true`).

Canlı liste:
```
LIVE changed=true rate=true size=2
FEED 1002 [B, x, r0] r999 handovers=true
```
`FEED` satırı: 1004 değişiklik başka thread'den geldi; sırayla ve en çok 3 UI aktarımında uygulandı.

309 test (tam takım, yazı tipleriyle) ~136 sn. ruff, format ve mypy temiz.

Açık kalan: tasarımda tabloyu tam dolduran satırlar 1px kenarlıkla dikey kaydırma çubuğu çıkarıyor (bulgu olarak not edildi).

## İlgili commit'ler
- `6ab8a29` feat(generators): Stage 9 tablo, liste ve combo verisi tasarımdan
- `8a15186` feat(generators): Stage 9 yükleniyor, boş ve hata durumları
- `15d2754` feat(generators): Stage 9 canlı tablo ve listeler
