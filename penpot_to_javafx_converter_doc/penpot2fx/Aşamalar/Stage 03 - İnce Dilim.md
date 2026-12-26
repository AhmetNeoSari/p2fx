---
durum: bekliyor
stage: 3
---
# Stage 03 - İnce Dilim

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Tek Login ekranı: 5 modül, FXML, temel CSS, ViewModel, mock.

## Görevler
- [ ] Maven çok modüllü şablon: contract, frontend, mock-backend, backend, app
- [ ] build-helper ile `generated` kaynak klasörleri
- [ ] Login için FXML, temel CSS, `messages.properties`
- [ ] ViewModelBase / ViewModel, ViewBase / View (generation gap)
- [ ] Contract arayüzleri, `NotImplemented`, `Backend` + ServiceLoader
- [ ] Mock backend (gecikme, `-Dapp.mock.fail`), real iskelet
- [ ] `Launcher`, backend seçimi
- [ ] Eklenti sürümleri Maven 3.5.4 ile uyumlu; Maven 3.5.4 / 3.6.3 / 3.9.9 ile derleme
- [ ] `ControlPanel` (ADR-005 kabul): status, switch, yüksek frekanslı label, input, komut. Tasarım test fabrikasında hazır (`build_control_panel`)
- [ ] `p2fx.yaml` yoksa `render_sample_config` çıktısını yaz, varsa dokunma
- [ ] Kullanıcıya sor: üretilen eylem ve listener adları (IR'da geçici olarak `pressPump`, `requestValve`, `onPump`)
- [ ] Derleme testi: JDK 21 `--release 11` ve JDK 11; JavaFX 17.0.21
- [ ] `backend` içine `import javafx` derlenmez testi
- [ ] Ek B beklenen davranışları 1-5

## Kabul ölçütleri
`mvn` ile derlenir, açılır, buton mock'u çağırır. `backend` içine JavaFX import'u derlenmez.

## Sonuç
_Henüz başlamadı._

## İlgili commit'ler
_Yok._
