---
kaynak: Penpot develop kaynak kodu (common/types/shape/interactions.cljc, frontend/ui/viewer/shapes.cljs, viewer.scss) + iki açık örnek
tarih: 2026-12-27
---
# Penpot prototip davranışı

← [[00 Ana Sayfa]] · [[ADR-013 Gezinme overlay ve include]]

## Etkileşim verisi
- Alanlar: `eventType`, `actionType`, `destination`, `positionRelativeTo`, `preserveScroll`, `animation`, overlay için `overlayPosType`, `overlayPosition` {x, y}, `backgroundOverlay`, `closeClickOutside`.
- Hedefsiz `close-overlay`'de `destination` boş metin (`""`) olabiliyor, `null` değil.
- Örneklerde görülenler:
  - Prototype: 11 click/navigate, 13 click/close-overlay, 1 click/open-overlay (center), 1 mouse-enter ve 1 mouse-leave (durum gösterimi);
  - satış panosu: 4 click/open-overlay (manual), 2 close-overlay.
- Örneklerdeki tıklanabilir öğeler bileşen kopyası board'lar ya da gruplar ve rol adı taşımıyor ("Sidebar menu", "Buttons / icon button / notifications", "logo link"). Çevirmek için `p2fx.yaml` `overrides` gerekiyor.

## Overlay konumu (`calc-overlay-position`)
- `manual`:
  - referans, bağın şekli board ise onun üst board'u (`frame-id`), değilse şeklin kendisi;
  - ayrıca şekil iç içe bir board'daysa o board'un noktası eklenir;
  - sonuç her durumda "bağın board'u + `overlayPosition`". Bağ bir board'daysa o board kendisi.
- Ötekiler: referans `positionRelativeTo` ya da yoksa base frame (ekran). Overlay referansın kutusu içinde hizalanır: `center` (w−ow)/2, `top-right` w−ow, `bottom-*` h−oh, ...
- Doğrulama:
  - Satış bildirim butonu (1726, 23) + (−366.66, −21.95) = (1359, 1). 440 genişliğindeki panel 1800'lük ekranın sağ kenarına oturuyor.
  - Kenar menüsü (0, 0) + (0.36, −1.25).
- Saklanan `positionRelativeTo` manual'de kullanılmıyor (viewer kendisi hesaplıyor).

## Overlay görünümü
- Arka plan katmanı yalnızca `closeClickOutside` ya da `backgroundOverlay` varsa çiziliyor. Karartma `rgb(0 0 0 / 0.2)`. İkisi de yoksa alttaki ekran tıklanabilir; toggle bu sayede çalışıyor.
- Ekran değişince (`go-to-frame`) açık overlay'ler kapanıyor.
- Animasyon türleri: `dissolve`, `slide` (`way`, `direction`, `offsetEffect`), `push` (yalnız navigate). Süre ms, `easing`.

## Kopya sayfalar
- Sayfa kopyalanınca şekil kimlikleri aynı kalıyor (satış örneğinde açık ve koyu tema sayfaları). `overrides` anahtarı `Sayfa/id:<kimlik>` bu yüzden gerekli.
