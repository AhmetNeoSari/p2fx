---
durum: bitti
stage: 7
---
# Stage 07 - Kontroller

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Kalan roller, durumlar, varyantlar, Modena sıfırlama.

## Görevler
- [x] Kalan roller (checkbox, radio, toggle, combo, list, table, date, slider, progress, image, password, textarea, link) tek tasarımda üretilip derleniyor ve açılıyor
- [x] Modena sıfırlama: tasarlanmış kontrolde durum varsayılanları, pasifte soluklaştırmanın kaldırılması; odak halkası her zaman
- [x] Varyant → pseudo-class (Türkçe karşılıklar dahil), durum ve anahtar değerleri, kenar kalınlığı telafisi
- [x] Simge + metin butonları (`graphic`, `contentDisplay`, durumda simge rengi)
- [x] Tab sırası okuma sırası (`viewOrder` ile çizim sırası korunur), ScrollPane odak almaz, TextArea'dan Tab ile çıkılır
- [x] Klavye gezinme testi ve durum renkleri testi (`tests/java/ControlsCheck.java`)

## Kabul ölçütleri
Klavyeyle gezilebilir. Bütün durumlar görünür.

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). Kararlar → [[ADR-012 Kontroller ve durumlar]]. Öğrenilenler → [[JavaFX stil davranışı]] ("Kontroller" bölümü).

**Test tasarımı** (`tests/penpot_factory.py::build_controls`):
- Yerleşimsiz bir board'da 18 kontrol ve etiket. Katmanlar okuma sırasının **tersine** eklendi, yani çizim sırası Tab sırasına yardım etmiyor.
- Varyant kümeleri:
  - buton: Varsayılan / Üzerinde / Basılı / Pasif / Odak (Türkçe);
  - giriş: default / hovered / focused;
  - durum lambası: OK / Warning / Alarm;
  - anahtar: On / Off.
- Bir simgeli buton (flex satır: simge + "Yenile").

**Klavyeyle gezilebilir** (`test_keyboard_reaches_every_control_in_reading_order`): üretilen uygulama açılır, ilk kontrole odak verilir ve Tab gönderilir. Sonuç:

```
ORDER name secret notes agree small large bold city items day level valve save refresh help orders
BACK orders
```

Odaklanabilir 16 kontrolün hepsine okuma sırasıyla gidiliyor, metin alanından da çıkılıyor. Shift+Tab ilk kontrolden sonuncuya dönüyor. Düzeltmeden önce sıra katman sırasıydı (tersten), ilk Tab ScrollPane'e gidiyordu, TextArea'da Tab takılıyordu.

**Bütün durumlar görünür** (`test_every_state_shows`): her pseudo-class tek başına açılıp hesaplanan arka plan ve metin rengi okunuyor:

```
STATE save:hover    bg=#3b82f6 text=#ffffff opacity=1.00
STATE save:pressed  bg=#1e3a8a text=#e0e7ff
STATE save:disabled bg=#9ca3af text=#f3f4f6 opacity=1.00
STATE save:focused  bg=#2563eb ... border=#2563eb (halka)
STATE name:focused  border=#7c3aed,#2563eb (tasarım + halka)
STATE lamp:warning  bg=#ca8a04 text=#000000
STATE lamp:alarm    bg=#dc2626 text=#ffffff
STATE valve:off     bg=#e5e7eb text=#374151
```

Hepsi varyant tasarımlarıyla aynı. Tasarlanmamış kontrollerde varsayılanlar (`refresh:hover` 0,85 opaklık, odak halkası) görünüyor. Ekran görüntüsü gözle de denetlendi: simge metnin solunda, onay kutusu metni kesilmiyor.

**Gerçek örnek:** Variant örneğinde (`samples/public/Variant examples v1.penpot`) birincil ve ikincil butonların hover/pressed/focused renkleri tasarımla aynı. Odak varyantının 5 px çizgisi dolgu telafisiyle metni kaydırmıyor (11,5 + 1 − 5 = 7,5).

**Testler:**
- `tests/test_controls.py`: Türkçe/İngilizce durum adları, status pseudo-class kuralı, analyzer'ın kardeş seçimi, durum CSS kuralları, okuma sırası ve `viewOrder`, simge `graphic`'i, ImageView, `.p2fx-screen`; iki Java testi.
- 280 test (~83 sn); ruff, ruff format, mypy temiz. Yeniden üretim belirlenimci (`p2fx diff`: değişiklik yok).

**Yolda bulunanlar:**
- `-p2fx-focus-color` `.root` üzerinde tanımlıydı. Sahne kökü ScrollPane olduğu için değişken hiç çözülmüyordu. Stage 6'daki CSS uyarısı denetimi bunu yakalamadı, çünkü odak durumu o testlerde hiç açılmıyordu.
- `image` rolü FXML'de yüklenmiyordu: yanlış import ve Region boyutları. Daha önce hiçbir test tasarımında `image:` yoktu.
- Onay kutusu metni, metin kutusundan hesaplanan sağ dolgu yüzünden kesiliyordu.

**Açık kalanlar:**
- Durum geçişlerinde animasyon yok; varyant efektleri (gölge) durum kuralına alınmıyor, raporlanıyor.
- İki yanında simge olan butonlar `graphic` olmuyor, simgeler çizilmiyor (raporlanıyor).
- `image` rolü, görsel bağlanana kadar boş; tasarımdaki dolgu yer tutucu olarak gösterilmiyor.

## İlgili commit'ler
- `a6fd961` feat(generators): Stage 7 kontroller — varyant durumları, odak, Tab sırası, simgeler
- `f775e67` fix(generators): image rolü FXML'de yüklenmiyordu
