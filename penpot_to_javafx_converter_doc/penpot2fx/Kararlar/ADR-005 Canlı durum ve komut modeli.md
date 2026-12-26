---
durum: kabul
tarih: 2026-12-26
---
# ADR-005 Canlı durum ve komut modeli

> 2026-12-26: Kullanıcı kararı bana bıraktı ("ADR-005'te özgürsün"). Öneri olduğu gibi kabul edildi; ayrıntılar uygulanırken değişebilir.

## Bağlam
[[Kullanım senaryosu]]: backend'in frontend'e kendiliğinden veri itmesi gerekiyor (durum değişimi, yüksek frekanslı ölçüm). SPEC 4.3'teki sözleşme yalnızca istek → cevap. Üretilen kodun kullanıcıya bakan biçimi değiştiği için CLAUDE.md'ye göre kullanıcıya sorulur.

## Önerilen model
1. **Yeni roller** (SPEC 3.1 tablosuna ek; `p2fx rules` metnine de girer):
   - `status:kimlik`: durum göstergesi. ViewModel'de enum property; değer CSS pseudo-class olur (`:on`, `:off`, `:fault`). Penpot'taki `State=On/Off/...` varyantları bu pseudo-class'ların stiline çevrilir. Tıklanabilirse bir komut da gönderir.
   - `switch:kimlik`: kaydırmalı anahtar. Gösterdiği değer backend'den **onaylanan** durumdur. Kullanıcı çekince komut gider, cevap gelene kadar "bekliyor" görünümü (`:pending`) gösterilir. İki yönlü bağlama yok.
   - Sayısal canlı değer için mevcut `label` kullanılır, biçim bayrağıyla: `label:pressure {format=%.1f bar}`.
2. **`p2fx.yaml`'da ekran başına `state` bölümü:**
   ```yaml
   screens:
     ControlPanel:
       state:
         pumpState: { type: "enum[ON, OFF, FAULT]", update: event }
         pressure:  { type: double, update: stream, maxRate: 20 }
       actions:
         setPump: { kind: command, request: [target] }
   ```
   `event`: her değişim sırasıyla işlenir. `stream`: en son değer kazanır; arayüz saniyede en fazla `maxRate` kez yenilenir.
3. **Sözleşme (saf Java 11, JavaFX yok, G5 korunur):** ekran başına `XxxListener` (varsayılan gövdeli `onPumpState(...)`, `onPressure(double)` metotları) ve `Subscription subscribe(XxxListener)`. Backend herhangi bir iş parçacığından çağırabilir.
4. **ViewModelBase (üretilen):** listener'ı uygular. `event` değerleri sırayla `ui.execute` ile aktarılır. `stream` değerleri birleştirilir: son değer bir `AtomicReference`'ta tutulur, aynı anda en fazla bir aktarım bekler, aktarımlar `maxRate` ile sınırlanır. `javafx.scene` yine yok. Testte `ui = Runnable::run` ve sahte saat kullanılır.
5. **Komut:** `kind: command` eylemi `CompletionStage<Void>` döner; başarı durumu değiştirmez, durum feed'den gelir. Hata `errorMessage` ve `onXFailure` üzerinden gösterilir.
6. **Mock backend:** `stream` değerleri için rastgele yürüyüş (sabit tohum, belirlenimci), komut gelince kısa gecikmeyle durumu değiştirip olay yayar, `-Dapp.mock.fail=setPump` ile hata.

## Aşama planı önerisi
Stage 3'teki ince dilime Ek B'nin Login ekranının yanında küçük bir `ControlPanel` ekranı eklenir: bir `status`, bir `switch`, bir yüksek frekanslı `label`, bir `input` ve bir komut butonu. Yanlış bir mimari ancak az kod varken ucuza düzeltilir; canlı veri bu ürünün asıl kullanım biçimi.

## Kullanıcıdan gelen bilgi
- Uygulama gerçek zamanlı; **30 Hz / 30 FPS yeterli** (2026-12-26). Varsayılan `maxRate` 30. Backend daha sık yayınlarsa ara değerler birleştirilir (son değer kazanır).
- Canlı değer sayısı bilinmiyor; varsayım ≤ 200.

## Açık
- Yok. Stage 2'de roller ve `p2fx.yaml` şeması, Stage 3'te `ControlPanel` dilimi.
