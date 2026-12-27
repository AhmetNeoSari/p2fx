---
durum: bitti
stage: 6
---
# Stage 06 - Stil

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Dolgu, gradyan, kenarlık, gölge, metin, font, görsel, path, token.

## Görevler
- [x] Ekran başına CSS, `tokens.css`, izinli özellik listesi (`fxml.CSS_PROPERTIES`)
- [x] Dolgu, gradyan (kenarlık dahil), kenarlık, gölge; birden çok gölge ve katman bulanıklığı FXML efekt zinciri
- [x] Metin, TextFlow, satır yüksekliği (`ViewSupport.lineHeight`), font yükleme (`fonts.py`, `Fonts.load()`)
- [x] Görsel dolgu (PNG/JPEG/GIF/BMP gömülü, WebP yer tutucu), path/bool → SVGPath ya da `BoolShape`, maske → clip
- [x] Path ayrıntıları: evenodd, çizgi ucu/birleşimi, ok başları, kesikli çizgi, döndürülmüş path
- [x] CSS uyarılarını testte hata say; görsel fark eşiği (`ImageDiff`, board resmiyle)
- [x] Stage 5'ten kalanlar: yazı tiplerinin yüklenmesi, büyük puntoda satır yüksekliği, içeriği boş boolean şekiller, kısıtla gerilen vektör şekiller

## Kabul ölçütleri
CSS uyarısı sıfır. Görsel fark eşiğin altında.

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). Kararlar → [[ADR-011 Stil eşlemesi]]. Öğrenilenler → [[JavaFX stil davranışı]], [[Penpot dosya formatı]] ("Stil" bölümü).

**CSS uyarısı sıfır:**
- Java harness'i (`tests/test_java_build.py::_run`) her çalıştırmada stderr'deki JavaFX CSS günlüğünü arıyor; satır varsa test düşüyor. Yol, bilerek bozuk CSS verilerek doğrulandı.
- Login, ControlPanel, lab ve satış panosu testleri bu denetimle geçiyor. Satış (4 ekran) ve Prototype (3 ekran) örnekleri elle de tarandı: uyarı yok.
- Üretici izin listesi dışında özellik yazmıyor; JavaFX bilinmeyen özelliği sessizce yok sayıyor.

**Görsel fark** (`tests/test_layout.py::test_sales_dashboard_looks_like_its_thumbnail`): ekran görüntüsü Penpot'un dosyada sakladığı board resmiyle karşılaştırıldı. Kanal farkı 48'den büyük piksel farklı sayıldı, eşik %3.

| Satış panosu `SalesLight` 1800×1340 | Piksel farkı | Kutu sapması |
|---|---|---|
| Stage 5 sonu (yedek yazı tipi) | — | %7,8 (metin dışı %3,5) |
| Poppins gömülü, satır yüksekliği | — | %2,1 |
| + boolean, maske, grup dolgusu, path dönüşü, evenodd, ok | **%1,5** | %2,3 (6 kök neden) |
| Aynısı, yazı tipi olmadan | %2,2 | %7,6 |

Kalan piksel farkı yazı kenarlarının yumuşatması; görüntüyü 1 px kaydırmak farkı artırıyor. Gelirdeki "€90,200" Karla 600 ister, dosyası elimizde yok, yedek yazı tipiyle sarılıyor.

**Gözle karşılaştırılanlar:**
- Satış panosu: avatarlar (maske ve boolean), gösterge oku, kenar çubuğu simgeleri (evenodd), "Sales past year" gradyanı board resmiyle aynı.
- Prototype `Home`: düzen aynı. Farklar eksik yazı tipleri (DM Sans, Trocchi) ve 4 WebP görsel (gri yer tutucu).

**Testler:**
- `tests/test_fonts.py`: sentetik sfnt ile ad ve ağırlık okuma, bozuk dosya, en yakın ağırlık, analyzer'ın dosya seçimi, eksik yazı tipi bilgi düzeyinde.
- `tests/test_fxml_style.py`: görsel dolgu ve gömme, WebP yer tutucusu, `BoolShape`, maske clip, ok başı ve evenodd, döndürülmüş path, grup dolgusu, efekt zinciri, `image` şekli, gradyan kenarlık, izin listesi.
- Lab tasarımına efekt zinciri ("glow") ve ölçeklenen path ("wave") eklendi; üç pencere boyutunda ölçülüyor.
- 263 test (~77 sn); ruff, ruff format, mypy temiz. Yeniden üretim belirlenimci (`p2fx diff`: değişiklik yok).

**Yolda bulunanlar:**
- Penpot döndürülmüş path içeriğini dönmüş hâliyle saklıyor; çift dönüş gösterge okunu yanlış açıya götürüyordu.
- Grupların `#000000` dolgusu çiziliyordu; avatarlar siyah görünüyordu.
- `fonts/` klasörü olan yeni çıktı klasörü "boş değil" diye reddediliyordu. Düzeltildi ve testlendi.
- Raporda biten aşamalara "ele alınacak" yazıyordu; kalıcı yaklaşıklıklar artık ayrı işaretleniyor.

**Açık kalanlar:**
- WebP görseller: yer tutucu. Çözücü için yeni bağımlılık gerekiyor; kullanıcıya soruldu.
- Grup içeren boolean alt şekilleri (satışta 2 küçük yer).
- Harf aralığı ve şekil içinde görsel dolgu: JavaFX karşılığı yok, raporlanıyor.

## İlgili commit'ler
- `27ddbc4` feat(generators): Stage 6 stil — yazı tipleri, metin, görseller, boolean, maske, efektler
- docs: Stage 6 sonucu, ADR-011, stil bulguları
