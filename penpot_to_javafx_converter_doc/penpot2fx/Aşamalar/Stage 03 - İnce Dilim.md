---
durum: bitti
stage: 3
---
# Stage 03 - İnce Dilim

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Tek Login ekranı: 5 modül, FXML, temel CSS, ViewModel, mock.

## Görevler
- [x] Maven çok modüllü şablon: contract, frontend, mock-backend, backend, app
- [x] build-helper ile `generated` kaynak klasörleri
- [x] Login için FXML, temel CSS, `messages.properties`
- [x] ViewModelBase / ViewModel, ViewBase / View (generation gap)
- [x] Contract arayüzleri, `NotImplemented`, `Backend` + ServiceLoader
- [x] Mock backend (gecikme, `-Dapp.mock.fail`), real iskelet
- [x] `Launcher`, backend seçimi
- [x] Eklenti sürümleri Maven 3.5.4 ile uyumlu; Maven 3.5.4 / 3.6.3 / 3.9.9 ile derleme
- [x] `ControlPanel` (ADR-005 kabul): status, switch, yüksek frekanslı label, input, komut. Tasarım test fabrikasında hazır (`build_control_panel`)
- [x] `p2fx.yaml` yoksa `render_sample_config` çıktısını yaz, varsa dokunma
- [x] Kullanıcıya sor: üretilen eylem ve listener adları → `pressPump()`, `requestValve(value)`, `onPump(...)`, `onPressure(double)` kabul ("devam")
- [x] Derleme testi: JDK 21 `--release 11` ve JDK 11; JavaFX 17.0.21
- [x] `backend` içine `import javafx` derlenmez testi
- [x] Ek B beklenen davranışları 1-5

## Kabul ölçütleri
`mvn` ile derlenir, açılır, buton mock'u çağırır. `backend` içine JavaFX import'u derlenmez.

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). Kararlar → [[ADR-008 Üretilen proje düzeni ve sahiplik]].

**Gösterilen (komutlar çalıştırılarak):**
- `p2fx generate login.penpot --out login`: 52 dosya, iki ekran (Login, Dashboard)
- `mvn -q package`: Maven 3.5.4, 3.6.3 ve 3.9.9 ile JDK 11'de, Maven 3.9.9 ile JDK 21'de (`--release 11`) derlendi. Sınıf sürümü 55.
- `backend` içine `javafx.beans.property` kullanan sınıf eklenince derleme `package javafx.beans.property does not exist` ile düştü.
- Ek B davranışları (harness `tests/java/LoginCheck.java`):
  1. boş kullanıcı adı: elle yazılmış `canLogin()` ile hiçbir şey olmadı
  2. buton kısa süre pasif oldu, sonra Dashboard açıldı
  3. `-Dapp.mock.fail=login`: "Mock failure: Login.login" yazısı çıktı, buton yeniden etkin oldu
  4. `-Dapp.backend=real`: çökme yok, "Henüz uygulanmadı: LoginApi.login"
  5. `button:forgotPassword` eklenip yeniden üretilince `LoginViewModel.java` aynı kaldı, `LoginApi` metodu kazandı, proje derlendi
- ControlPanel (`ControlPanelCheck.java`): status `:on` → komut → `:off`; switch onay gelene kadar eski değerde ve `:pending`; `pressure` 60 Hz mock'tan 2 sn'de 58 güncelleme (30 Hz sınırı) ve `%.1f bar` biçimi; ekrandan çıkınca akış durdu; `-Dapp.mock.fail=requestValve` ile switch kapalı kaldı.
- `java -jar` açılışı: Monocle headless ile mock ve real backend 6 sn hatasız açık kaldı. `DISPLAY` yokken anlaşılır mesajla çıkıyor.
- Belirlenimcilik: iki üretim `diff -r` ile aynı; değişiklik yokken yeniden üretim "0 dosya yazıldı".
- Gerçek tasarım denemesi: satış panosu dört ekran olarak üretildi (overrides ile), derlendi ve açıldı. En büyük FXML 380 KB, yükleme ~2 sn. Görünüm büyük ölçüde doğru. Farklar (font yok, dar metin kırılıyor, maske ve boş path) raporda Stage 5/6'ya yazılı.
- 218 test (java testleri dahil ~40 sn); ruff, ruff format ve mypy temiz.

**Yolda bulunanlar:**
- Penpot şekil kimlikleri sayfa içinde benzersiz; çoğaltılmış sayfa aynı kimlikleri taşıyor → analyzer düzeltildi ([[Penpot dosya formatı]]).
- Switch tipi boolean değilse hata; `load`/`subscribe` adlı eylem API ile çakıştığı için hata.
- İçinde yalnızca `p2fx.yaml` olan klasör "boş" sayılıyor (önce yaml yazıp sonra üretmek doğal akış).
- Rapor tekrar eden uyarıları koda göre grupluyor.

**Sonraki aşamaya kalanlar:** status/switch varyant renklerinin CSS'e çevrilmesi Stage 7'de (şimdilik raporda not). Yeniden adlandırma takibi (`--accept-renames`) Stage 4'te.

## İlgili commit'ler
- `c5513b3` fix(analyzer): şekil kimlikleri sayfa içinde benzersiz; switch yalnızca boolean
- `8a6ff47` feat(generators): beş modüllü Maven/JavaFX projesi üretimi
- `949a1d0` feat(writer): lock dosyası ve bütün yazma
- `f27e519` feat(cli): generate komutu
- `f79c529` test(java): Maven ve JDK 11 ile derleyip Ek B davranışlarını sürme
- etiket `stage-3`
