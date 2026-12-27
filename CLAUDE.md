# CLAUDE.md: penpot2fx

`penpot2fx`, Penpot'un dışa aktardığı `.penpot` dosyasını MVVM mimarisinde, Java 11 ile
çalışan çok modüllü bir JavaFX/Maven projesine çeviren komut satırı aracıdır (`p2fx`).
Tasarım değişince yeniden üretilir ve elle yazılmış kod kaybolmaz.

- Tam tanım ve zorunlu gereksinimler: `SPEC.md` (bağlayıcı; bu dosya onun özeti değil)
- Proje hafızası (Obsidian vault): `penpot_to_javafx_converter_doc/penpot2fx/`
  - `00 Ana Sayfa.md`: durum ve aktif aşama. Stage durumu burada tutulur, CLAUDE.md'de değil.
  - `Welcome.md` ve `.obsidian/` kullanıcınındır, dokunma.
- Dil: kullanıcıyla konuşma, vault notları ve commit açıklamaları Türkçe. Kod, yorumlar,
  tanımlayıcılar ve üretilen Java İngilizce. Aracın kullanıcıya verdiği mesajlar Türkçe.

## Komutlar (hepsi bu makinede çalıştırılarak doğrulandı)

Bu makinede ROS `PYTHONPATH` ayarlıyor ve `.venv`'e sızıyor. **Her Python komutunu
`env -u PYTHONPATH` ile çalıştır** (ya da kabukta önce `unset PYTHONPATH` yap).
Conda'daki python'u kullanma; `.venv` conda dışı `~/.local/bin/python3.12` ile kuruldu.

```bash
# Kurulum (sıfırdan)
env -u PYTHONPATH ~/.local/bin/python3.12 -m venv .venv
env -u PYTHONPATH .venv/bin/pip install -r requirements-dev.txt
env -u PYTHONPATH .venv/bin/pip install --no-build-isolation --no-deps -e .

# Test, lint, tip denetimi
env -u PYTHONPATH .venv/bin/pytest                    # ~215 sn; örnek dosyalar / JDK yoksa ilgili testler atlanır
env -u PYTHONPATH .venv/bin/pytest -m "not slow"      # ~13 sn; büyük örnekleri okumaz, Maven çalıştırmaz
env -u PYTHONPATH .venv/bin/pytest -m java            # ~180 sn; üretilen projeyi mvn + JDK 11 ile derleyip sürer, yerleşimi, görüntüyü, Tab sırasını, gezinmeyi ölçer
# P2FX_TEST_FONTS=<klasör>: satış panosu testleri o klasördeki TTF'leri gömer (Poppins repoda yok)
env -u PYTHONPATH .venv/bin/ruff check .
env -u PYTHONPATH .venv/bin/ruff format --check .     # düzeltmek için: ruff format .
env -u PYTHONPATH .venv/bin/mypy                      # strict, src + tests

# Çalıştırma
env -u PYTHONPATH .venv/bin/p2fx --help
env -u PYTHONPATH .venv/bin/python -m penpot2fx --help
env -u PYTHONPATH .venv/bin/p2fx inspect "samples/public/Variant examples v1.penpot"
```

Java tarafı (Stage 3'ten itibaren):

```bash
export JAVA_HOME=~/.local/opt/jdk-11.0.33.1+1          # JDK 11 (Temurin), PATH'te değil
mvn -version                                            # 3.9.9, ~/.local/bin/mvn (önbellekteki dağıtıma bağ)
# Sistem JDK'sı 21: /usr/lib/jvm/java-21-openjdk-amd64 (--release 11 ile de derle)
# Eski Maven'lar: ~/.local/opt/apache-maven-3.5.4/bin/mvn, ~/.local/opt/apache-maven-3.6.3/bin/mvn

# Üret, derle, çalıştır (çıktıyı scratchpad'e ver; pencere açar, DISPLAY gerekir)
env -u PYTHONPATH .venv/bin/p2fx generate tasarim.penpot --out /tmp/.../proje
env -u PYTHONPATH .venv/bin/p2fx diff tasarim.penpot --out /tmp/.../proje --patch   # yazmaz
env -u PYTHONPATH .venv/bin/p2fx verify [tasarim.penpot] --out /tmp/.../proje       # mvn (PATH'te) + testler + ekran resimleri/farkları -> proje/verify/
(cd /tmp/.../proje && mvn -q package && java -jar app/target/myapp.jar)
```

Java harness'i (`tests/java/`, JUnit yok) pencere göstermez ama GTK için `DISPLAY` ister;
yoksa `java` testleri atlanır. Her çalıştırmada JavaFX CSS uyarısı test hatası sayılır. Kullanıcının masaüstünde pencere açma: sahne görüntüsü al.

Bağımlılık ekleyince ya da güncelleyince: `requirements*.txt` içinde tam sürüm (`==`)
kullan, geçişli bağımlılıkları da yaz, wheel'in `manylinux_2_28` veya daha eski olduğunu
denetle (SPEC 9.2).

## Klasör haritası

```
SPEC.md                    bağlayıcı tanım
src/penpot2fx/             araç (Python 3.12, src düzeni)
  cli.py                   argparse, komutlar, çıkış kodları
  errors.py                ExitCode, P2fxError, PenpotFormatError
  diagnostics.py           uyarı/hata toplama (sessiz atlama yok)
  reader/archive.py        güvenli ZIP, sınırlar, zstd
  reader/package.py        sürüm 1/2/3 düzenleri -> model
  reader/expand.py         eksik alanları geri doldurma (Penpot expand-shape)
  model.py                 Package, PenpotFile, Page, Shape (ham veri, kanonik biçim)
  tokens.py                DTCG token setleri, göndermeler
  inspect.py               `p2fx inspect` çıktısı
  versions.py              hedef Java/JavaFX/Maven eklenti sürümleri (tek kaynak)
  naming.py identifiers.py javatypes.py   rol:kimlik adları, Java adları, tip ifadeleri
  config.py sample_config.py              p2fx.yaml şeması (satır numaralı) ve örneği
  fonts.py                 TTF/OTF ad ve OS/2 tabloları, aile/ağırlık eşleştirme
  analyzer/                model -> IR (core: anlam, convert: stil/yerleşim, states: varyant durumları)
  ir.py                    generator'ların gördüğü tek veri
  lint.py rules.py         `p2fx lint`, `p2fx rules`
  generators/              IR -> dosyalar (javamodel, fxml, project, report)
  templates/               Jinja şablonları (contract, frontend, mock, backend, app, maven)
  verify.py                `p2fx verify`: derleme, surefire sayımı, ekran karşılaştırma, verify-report.md
  java/ScreenCheck.java    verify'ın ekran resmi/fark programı (araçla gelir, projeye girmez)
  writer.py                lock dosyası, bütün yazma, sahiplik (generated / user / example)
  regen.py                 yeniden üretim: kaybolan adlar, silinenler, sahipsiz dosyalar
tests/                     pytest; conftest.py örnek dosya fixture'ı
  penpot_factory.py        1/2/3 düzeninde .penpot yazan yardımcı (Penpot yazıcısının taklidi)
  java/                    üretilen uygulamayı süren Java programları (Fx, LoginCheck, LayoutDump, ImageDiff, ControlsCheck, NavigationCheck, PartsCheck, WindowCheck, DataCheck, ...)
  layout_check.py          LayoutDump çıktısını tasarımdaki kutularla karşılaştırma, board resmi
samples/public/            açık örnek .penpot dosyaları (git'e girmez, yoksa testler atlanır)
samples/private/           kullanıcının dosyaları: gizli, içeriğini vault'a/teste kopyalama
scripts/                   fetch_wheels.py, pack.py, setup_offline.sh (Stage 11)
penpot_to_javafx_converter_doc/penpot2fx/   vault
```

Hedef akış: `.penpot -> reader -> model -> analyzer -> IR -> generators -> writer`.

## Değişmez kurallar

1. Üç `.penpot` düzeni (manifest `version` 1, 2, 3) her zaman okunur. Düzen farkı
   `reader` içinde biter; geri kalan kod farkı bilmez.
2. Generator'lar ham Penpot verisini görmez, yalnızca IR'ı görür.
3. Kullanıcının dosyalarına (`src/main/java`, `src/main/resources/overrides.css`,
   `p2fx.yaml`) yeniden üretimde yazılmaz. Yazma işlemi bütündür.
4. `contract`, `backend` ve `mock-backend` modüllerinde JavaFX bağımlılığı yoktur; bu
   kural belgeyle değil, derlemeyle sağlanır.
5. Üretilen ViewModel `javafx.scene` import etmez (yalnızca `javafx.beans`,
   `javafx.collections`).
6. Çıktı belirlenimcidir: aynı girdi bayt bayt aynı çıktıyı verir. Zaman damgası,
   rastgele kimlik ve sırasız küme yok. Dönüştürme sırasında ağ veya yapay zekâ çağrısı yok.
7. Üretilen Java, Java 11 sözdiziminde kalır: `record`, switch ifadesi, metin bloğu,
   `Stream.toList()` yok. `module-info.java` yok.
8. Dönüştürülemeyen hiçbir şey sessizce atlanmaz; raporlanır. Hiçbir durumda çökme.
9. ZIP `extractall` ile açılmaz; yol taşması ve boyut sınırları denetlenir.
10. Türkçe harfler sabit tabloyla çevrilir; `str.lower()`'a güvenme, Java'da `Locale.ROOT`.

## Çalışma biçimi

1. Oturum başında vault'ta `00 Ana Sayfa.md` ve aktif aşama notunu oku.
2. İşi küçük adımlara böl; her adımda test yaz, çalıştır, lint ve mypy'ı geçir.
3. Testleri geçen her anlamlı adımda commit at: `feat(reader): sürüm 2 parça okuma`.
   Aşama sonunda `stage-N` etiketi koy. Push yapma, geçmişi yeniden yazma.
4. Penpot veya JavaFX hakkında öğrendiğini `Bulgular/` altına, kararları `Kararlar/ADR-NNN`
   olarak yaz. Gerçek dosya SPEC ile çelişirse dosya haklıdır; farkı not et.
5. Oturum sonunda aşama notunu, `00 Ana Sayfa.md`'yi ve `Günlük.md`'yi güncelle.
   Senin bulamayacağın şeyler `Kullanıcıdan Beklenenler.md`'ye girer.

## Bitti tanımı

- `pytest`, `ruff check`, `ruff format --check` ve `mypy` temiz.
- Aşamanın kabul ölçütü komutlar **gerçekten çalıştırılarak** gösterildi (çıktısıyla).
- Vault güncel: aşama notu (görevler, sonuç, commit'ler), Ana Sayfa, Günlük.

## Ne zaman sorulur

**Kullanıcıya sor:**
- Üretilen kodun kullanıcıya bakan biçimi (dosya düzeni, sınıf/metot adları, kancalar) değişecekse
- Bir zorunlu gereksinim (SPEC G1-G9 ve "zorunlu" bölümler) uygulanamıyorsa
- Yeni, ağır bir bağımlılık gerekiyorsa
- `sudo` gerektiren her şey: komutu kullanıcıya ver, kendin çalıştırma

**Sorma; karar ver ve ADR yaz:** iç yapı, kütüphane içi seçimler, test düzeni.
