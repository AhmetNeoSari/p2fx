---
durum: bitti
stage: 2
---
# Stage 02 - Anlam

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Roller, `p2fx.yaml`, eylemler, IR, `lint`, `rules`.

## Görevler
- [x] `rol:kimlik {bayrak}` ayrıştırıcı; `/`, ` / ` biçimlerini de kabul et (`naming.py`)
- [x] Kimliği Java adına çevirme: Türkçe harf tablosu, anahtar kelime çakışması (`identifiers.py`)
- [x] `p2fx.yaml` şeması (pydantic), satır numaralı hata (`config.py`), yorumlu örnek (`sample_config.py`; dosyaya yazma Stage 3'te `generate` ile)
- [x] `overrides`: ad belirsizse adayları listeleyip hata
- [x] Eylem türü: navigation / backend / local / backend + onSuccess / command
- [x] IR: ekran, düğüm, yerleşim, stil, metin, eylem, alan, canlı durum (`ir.py`)
- [x] `lint` ve `lint --format prompt` (`lint.py`)
- [x] `rules` (Ek A) + ADR-005 rolleri (`status`, `switch`) (`rules.py`)
- [x] ADR-005: `p2fx.yaml` içinde `state` (event / stream, `maxRate` varsayılanı 30) ve `kind: command`
- [x] Analyzer'da bilinmeyen yerleşim / etkileşim / stil değerlerini uyar (`value-unknown`, `unsupported-*`)
- [x] Ek B'deki Login tasarımını test üreticisiyle kur (`build_login`), ayrıca ADR-005 için `build_control_panel`
- [x] `inspect` ve `lint` için `--config`; `inspect` artık ekran / rol / alan / eylem özeti de verir

## Kabul ölçütleri
Login örneğinde ekran, 2 giriş, 1 buton ve 1 backend eylemi bulunur

## Sonuç
Kabul ölçütü sağlandı (`tests/test_analyzer.py::test_login_acceptance` ve CLI ile):

```
$ p2fx inspect login.penpot --config login.yaml
Ekranlar (Login example): 2
  - Login (ekran, başlangıç) [Screens / screen:Login]
      Roller: button 1, form 1, input 1, label 1, password 1
      Alanlar: username, password
      Eylemler: login (backend)
  - Dashboard (ekran) [Screens / screen:Dashboard]
$ p2fx lint login.penpot --config login.yaml --strict
Sorun bulunmadı.   (çıkış 0)
```

`login` eylemi: istek `username`, `password` (parola `sensitive`), cevap `displayName: String`, `onSuccess: Dashboard`. `label:errorMessage` ayrılmış kimlik olarak alan üretmedi.

ControlPanel (ADR-005): `pump` → `enum[ON, OFF, FAULT]` (varyantlardan; `Disabled` etkileşim durumu olarak dışarıda), `valve` → `boolean`, `pressure` → `double`, stream, 30 Hz; komutlar `pressPump`, `requestValve`, `apply`.

Gerçek örnekler: üç açık dosyada rol adı yok. `lint` tek hata ("ekran bulunamadı") ve üst düzey board listesiyle çıkar (1), çökme yok. Prototype örneğinde `overrides` ile üç ekran tanımlanınca gezinme bağları ve rolsüz etkileşimler doğru raporlandı.

Testler: 184 geçti (~13 sn; hızlı küme 171, ~1.7 sn). ruff, ruff format ve mypy (strict) temiz.

Kararlar: [[ADR-007 Anlam katmanı ve IR]].

### Yol üstünde düzeltilenler
- Test fabrikası flex çocuklarını Penpot gibi ters sırada yazmıyordu; düzeltildi (SPEC 2.3).
- Etiketler varsayılan isteğe giriyordu (`apply` isteğinde `pressure`); giriş rolleriyle sınırlandı.
- Standart dışı YAML etiketi sessizce yok sayılıyordu; artık hata.
- `Inputs / search` gibi bileşen yolu adları gürültülü uyarı üretiyordu; bilgi düzeyine indirildi.

## İlgili commit'ler
- `dc81b78` feat(naming): rol:kimlik ayrıştırıcı, Java adları ve tip ifadeleri
- `af8d48a` feat(config): satır numaralı p2fx.yaml şeması
- `a6a5324` feat(analyzer): ekranlar, roller, alanlar, eylemler ve IR
- `15dc349` feat(cli): lint, lint --format prompt, rules ve inspect ekran özeti
- etiket `stage-2`
