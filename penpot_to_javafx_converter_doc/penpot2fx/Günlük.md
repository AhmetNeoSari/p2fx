---
durum: aktif
---
# Günlük

← [[00 Ana Sayfa]]

## 2026-12-26
- SPEC okundu, ortam incelendi, Bölüm 13 soruları cevaplandı → [[ADR-002 Hedef ortam ve açık soruların cevapları]].
- JDK 11 (Temurin) `~/.local/opt` altına kuruldu; Maven önbellekten kullanılıyor. ROS `PYTHONPATH` tuzağı bulundu → [[Geliştirme ortamı]].
- [[Stage 00 - Temel]] bitti: `.venv`, sabit bağımlılıklar, `p2fx` iskeleti, 22 test, ruff ve mypy temiz. Etiket `stage-0`.
- Sıradaki: [[Stage 01 - Okuma]] (kullanıcının onayını bekliyor).
- Kullanıcı hedef senaryoyu anlattı → [[Kullanım senaryosu]]; canlı veri için öneri → [[ADR-005 Canlı durum ve komut modeli]]. Hedefte Java 11 var, Maven sürümü bilinmiyor, Docker istenmiyor. Maven geliştirme makinesinde PATH'e alındı.
- Kullanıcı: 30 Hz / 30 FPS yeterli; iş yerinde kurumsal Maven deposu var → `maven-repo/` taşınmayacak; hedef Maven sürümü bilinmiyor.
- Kullanıcı ADR-005'i bana bıraktı → kabul. [[Stage 01 - Okuma]] bitti (`stage-1`): üç düzen, eksik alanlar, token, `inspect`. Penpot kaynak kodundan format doğrulandı → [[Penpot dosya formatı]]. Board küçük resimleri görsel referans olarak kullanılabilir.
- [[Stage 02 - Anlam]] bitti (`stage-2`): ad kuralı, Java adları, satır numaralı `p2fx.yaml`, analyzer ve IR, `lint` (metin / prompt), `rules`, ADR-005 rolleri. Login kabul ölçütü CLI ile gösterildi. 184 test. Kararlar → [[ADR-007 Anlam katmanı ve IR]].
- Örnek dosyalardaki varyant özelliği küçük harfli `state` ve Ek A'daki etkileşim durumlarını taşıyor; status enum'una girmemeleri gerekti.

## 2026-12-27
- Kullanıcı Stage 2 sonundaki adları "devam" ile kabul etti (`pressPump()`, `requestValve(value)`, `onPump(...)`, `onPressure(double)`).
- [[Stage 03 - İnce Dilim]] bitti (`stage-3`): `p2fx generate`, beş modüllü proje, lock ve bütün yazma, rapor, Java harness. Ek B 1-5 ve ControlPanel davranışı çalıştırılarak gösterildi; Maven 3.5.4 / 3.6.3 / 3.9.9 ve JDK 11 / 21 ile derlendi. 218 test. Kararlar → [[ADR-008 Üretilen proje düzeni ve sahiplik]].
- Satış panosu örneği gerçek tasarım denemesi olarak üretildi, derlendi, açıldı. Penpot şekil kimliklerinin sayfa içinde benzersiz olduğu bu sırada ortaya çıktı → [[Penpot dosya formatı]].
- Kullanıcı "devam" dedi. [[Stage 04 - Yeniden Üretim]] bitti (`stage-4`): adlandırma sabitleme ve `--accept-renames`, yaml takma adları, kaybolan adların `dosya:satır` raporu, silinen öğe/ekran, sahipsiz dosyalar, `p2fx diff`. SPEC 6’nın her durumu testli; 231 test. Kararlar → [[ADR-009 Yeniden üretim ve yeniden adlandırma]].
- Kullanıcı "devam" dedi. [[Stage 05 - Yerleşim]] bitti (`stage-5`): flex dağılımları, align-self, grid yüzde ve hücre hizası, `ConstraintPane`, kırpma, ScrollPane. Satış panosunda sapma %94'ten metin dışı %3,5'e indi; kalanı yazı tipi. Lab tasarımı üç pencere boyutunda testli; 242 test. Kararlar → [[ADR-010 Yerleşim eşlemesi]], ölçümler → [[Penpot yerleşim davranışı]].
- Kullanıcı "devam" dedi. [[Stage 06 - Stil]] bitti (`stage-6`):
  - yazı tipi dosyaları okunup gömülüyor; Penpot satır yüksekliği kuralı uygulanıyor;
  - TextFlow, görsel dolgu, hesaplanan boolean şekiller, maske, path ayrıntıları, efekt zinciri;
  - CSS uyarısı testte hata; board resmiyle piksel karşılaştırması.

  Satış panosunda piksel farkı %1,5, eşik %3. 263 test. Kararlar → [[ADR-011 Stil eşlemesi]], öğrenilenler → [[JavaFX stil davranışı]].
- WebP görseller JavaFX'te açılmıyor; çözüm için kullanıcıya soru → [[Kullanıcıdan Beklenenler]] #8.
- Kullanıcı "devam" dedi (WebP sorusu cevapsız; yer tutucu sürüyor). [[Stage 07 - Kontroller]] bitti (`stage-7`):
  - varyant kardeşlerinden durum kuralları (Türkçe adlar dahil), kenar kalınlığı telafisi, odak halkası;
  - simgeli butonlar `graphic` oldu; Tab sırası okuma sırası, çizim sırası `viewOrder` ile korunuyor;
  - `.root` değişkenleri ScrollPane yüzünden hiç çözülmüyormuş, `.p2fx-screen`'e taşındı; `image` rolü FXML'de yüklenmiyormuş, düzeltildi.

  Klavye ve durum renkleri çalışan uygulamada ölçülüyor. 280 test. Kararlar → [[ADR-012 Kontroller ve durumlar]].
- Kullanıcı "devam" dedi. [[Stage 08 - Gezinme]] bitti (`stage-8`):
  - overlay'ler aynı pencerede, Penpot'un konum kuralıyla (kaynak koddan okundu → [[Penpot prototip davranışı]]); karartma, dışarı tıklama, toggle, modal Tab;
  - `include` parçaları `fx:include` ile, paylaşılan ViewModel;
  - animasyonlar raporlanıyor; `overrides` için `Sayfa/id:` anahtarı.

  Satış ve Prototype örneklerinde overlay'ler doğru yerde. 292 test. Kararlar → [[ADR-013 Gezinme overlay ve include]].
- Kullanıcıya bakan değişiklik: diyaloglar artık ayrı pencere değil → [[Kullanıcıdan Beklenenler]] #9.
- Kullanıcı "ayrı pencerede açılması gereken diyaloglar var. devam" dedi. `p2fx.yaml` `window: modal | modeless` eklendi (`bae6aa0`, ADR-013 madde 8); #9 kapandı. Ardından [[Stage 09 - Veri]] başladı.
- Kullanıcı iki soruyu cevapladı: tablo/liste verisi hem load hem canlı; combo seçenekleri hem backend hem sabit (`{options=…}`).
- [[Stage 09 - Veri]] bitti (`stage-9`):
  - tablo kolonları, liste satır şablonu, combo seçenekleri tasarımdan; satır tipi ve örtük load;
  - yükleniyor / boş / hata durumları, `reload()`, mock boş anahtarı;
  - canlı tablo ve listeler (`ListChange`, `ListFeed`).

  Mock tabloyu tasarımın satırlarıyla dolduruyor, her durum backend olmadan gösteriliyor. 309 test. Kararlar → [[ADR-014 Veri koleksiyonlar]], JavaFX tablo bulguları → [[JavaFX stil davranışı]].
- Kullanıcı yeni bir örnek ekledi (`Yeni_Dosya.penpot`, denizcilik HMI operatör konsolu) ve "devam" dedi. Dosya testlere girdi; Penpot 2.20/MCP dosyasının farkları → [[Penpot dosya formatı]].
- [[Stage 10 - Doğrulama]] bitti (`stage-10`):
  - `p2fx verify`: derleme, testler, ekran resimleri, referansla fark resimleri, `verify/verify-report.md`;
  - her ekran için örnek ViewModel testi (JUnit 5, bir kez yazılır);
  - rapordaki "Sıradaki işler" tasarıma göre.

  Satış panosu tek komutla %1,52 farkla geçiyor. 322 test. Kararlar → [[ADR-015 Doğrulama ve örnek testler]].
- Kullanıcı HMI tasarımının eksiklerini ve gelecek tasarımlar için genel bir prompt istedi. `p2fx rules` metni genişletildi (28 madde): ekran kopyası ve durum board'u yasağı, include, combo `{options}`, `Checked` varyantı, tablo/liste çizimi, yerleşim, gezinme, desteklenmeyen stiller, son kontrol listesi. Her madde koddaki rol, bayrak ve varyant adlarıyla karşılaştırıldı.
- Kullanıcı tasarımı güncelledi (`samples/Yeni_Dosya_1.penpot`, git'e girmedi) ve sıradaki adımı sordu. Araçta düzeltilenler:
  - `{format=%.1f}` gibi biçimler alan tipini belirliyor (önceden ekran açılışta çöküyordu); tek değer taşımayan biçim hata;
  - flex içindeki mutlak konumlu öğeler boyut alıyor ve doğru sırada çiziliyor; simge yönü çizimden;
  - başlangıç ekranı artık diyalog seçilmiyor; mock tasarımda çizili durumla başlıyor;
  - yeni uyarılar: `control-in-control`, `cells-without-row`, `state-content`; `p2fx rules` bunlara göre genişledi.

  Geçici `overrides` ile 19 ekran derleniyor ve çiziliyor. Tasarımda 10 lint hatası kaldı → [[Kullanıcıdan Beklenenler]] #10, #11.
- `test_data.py` içindeki iki yükleniyor testi önceki commit'te de ara sıra düşüyordu (mock 400 ms); testte gecikme 2 sn verildi.
- README yazıldı (`8a246bc`). Kullanıcı düzeltme metnini tasarımcı yapay zekâya verdi; yeni dosya (`samples/Yeni_Dosya_2.penpot`, git'te değil) 0 hata, 4 uyarı ile `overrides` olmadan üretiliyor: 19 ekran çiziliyor, 58 test geçiyor. Ortaya çıkan araç hataları düzeltildi:
  - `layoutItemZIndex` okunmuyordu, şeritler tabloyu örtüyordu;
  - çizilmiş checkbox JavaFX kutusunun yanında ikinci kutu oluyordu; `Checked=true` çizili kutu ve toggle artık seçili başlıyor;
  - tablo yazısı satırda tasarlanan yükseklikte.

  348 test. Açık: tasarımda son tablo satırları kısa olduğundan kaydırma çubuğu çıkıyor; duruma göre yazı kararı (#11) bekliyor.
