# penpot2fx

Penpot'tan dışa aktarılan `.penpot` dosyasını, çalışan bir JavaFX/Maven projesine çeviren
komut satırı aracı (`p2fx`). Üretilen uygulama backend olmadan, örnek veriyle açılır.
Tasarım değişince yeniden üretilir ve elle yazdığınız kod korunur.

```
tasarim.penpot  →  p2fx generate  →  JavaFX projesi  →  mvn package  →  java -jar
```

## Gerekenler

| | Sürüm | Denetleme |
|---|---|---|
| Python | 3.12 (conda dışı) | `~/.local/bin/python3.12 --version` |
| JDK | 11 veya üstü (11 ve 21 ile denendi) | `java -version` |
| Maven | 3.5.4 veya üstü | `mvn -version` |

İlk kurulum ve ilk derleme paketleri indirmek için internet ister. Dönüştürme ağa bağlanmaz.

## 1. Kurulum (bir kez)

Aşağıdaki bütün `p2fx` komutları bu klasörden çalıştırılır.

```bash
cd ~/workplace/penpot_to_javafx_converter
unset PYTHONPATH          # ROS kuruluysa şart; her yeni terminalde tekrarlayın

~/.local/bin/python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install --no-build-isolation --no-deps -e .

.venv/bin/p2fx --version
```

`.venv` klasörü zaten varsa yalnızca `unset PYTHONPATH` yeterlidir.

## 2. Tasarımı denetle

Penpot'ta dosyayı `.penpot` olarak dışa aktarın, sonra:

```bash
.venv/bin/p2fx lint tasarim.penpot
```

**Hata** varsa `generate` hiçbir şey yazmaz; önce hatalar düzeltilmelidir. **Uyarı** üretimi
durdurmaz. Çıktıyı Penpot'a bağlı bir yapay zekâya vermek için `--format prompt` ekleyin.

Araç katmanları adlarından tanır (`screen:Login`, `button:login`, `input:username` ...).
Kuralların tamamı:

```bash
.venv/bin/p2fx rules
```

## 3. Projeyi üret, derle, çalıştır

```bash
.venv/bin/p2fx generate tasarim.penpot --out ~/projeler/uygulamam

cd ~/projeler/uygulamam
mvn -q package
java -jar app/target/myapp.jar
```

`myapp`, `p2fx.yaml` içindeki `artifactId` değeridir; değiştirirseniz jar'ın adı da değişir.
Jar'ı tek başına taşımayın: yanındaki `app/target/lib/` klasörüne ihtiyacı vardır.

### Çalıştırma seçenekleri

`-D` seçenekleri `-jar`'dan **önce** yazılır:

| Seçenek | Etkisi |
|---|---|
| `-Dapp.backend=mock` | Örnek veri (varsayılan) |
| `-Dapp.backend=real` | Sizin yazdığınız backend; yazılmamış işlemler "henüz uygulanmadı" der |
| `-Dapp.mock.delay=2000` | Örnek yanıtları 2 saniye geciktirir (yükleniyor durumunu görmek için) |
| `-Dapp.mock.fail=login` | Adı verilen işlem hata verir; `*` hepsi |
| `-Dapp.mock.empty=load` | Adı verilen işlem boş liste döndürür |

```bash
java -Dapp.mock.fail=login -jar app/target/myapp.jar
```

## Katman adları hazır değilken denemek

Penpot'un örnek dosyaları gibi adlandırılmamış tasarımlarda "Tasarımda ekran bulunamadı"
hatası alırsınız. Penpot'a dokunmadan, çıktı klasörüne bir `p2fx.yaml` koyarak rol
verebilirsiniz. `samples/public/` içindeki satış panosuyla:

```bash
mkdir -p ~/projeler/pano
cat > ~/projeler/pano/p2fx.yaml <<'EOF'
overrides:
  "Dashboard light mode/Sales Dashboard light mode": { role: screen, id: SalesDashboard }
EOF

.venv/bin/p2fx generate samples/public/sales-dashboard-example-template.penpot --out ~/projeler/pano
cd ~/projeler/pano
mvn -q package
java -jar app/target/myapp.jar
```

Anahtar, sayfa ve board adıdır (`p2fx inspect` listeler) ya da `"id:<şekil kimliği>"`.

`generate`, `--out` klasöründeki `p2fx.yaml` dosyasını kendiliğinden okur. `lint` ve
`inspect` için yolunu verin: `p2fx lint tasarim.penpot --config ~/projeler/pano/p2fx.yaml`

## Tasarım değişince

Yeni `.penpot` dosyasıyla aynı `--out` klasörüne yeniden üretin:

```bash
.venv/bin/p2fx diff tasarim.penpot --out ~/projeler/uygulamam       # yazmadan ne değişecek
.venv/bin/p2fx generate tasarim.penpot --out ~/projeler/uygulamam
```

| Sizin; yeniden üretimde değişmez | Aracın; elle değiştirmeyin |
|---|---|
| `*/src/main/java/` | `*/src/main/generated/` |
| `frontend/src/main/resources/overrides.css` | `*/src/main/generated-resources/` |
| `p2fx.yaml` | `.p2fx/`, `p2fx-report.md` |

- Ekran davranışı: `frontend/src/main/java/.../<Ekran>ViewModel.java`
- Gerçek backend: `backend/src/main/java/.../RealBackend.java`
- Dönüştürülemeyenler ve sıradaki işler: `p2fx-report.md`

## Sonucu denetle

```bash
.venv/bin/p2fx verify --out ~/projeler/uygulamam
```

Projeyi derler, testlerini çalıştırır ve pencere açmadan her ekranın resmini çeker. Sonuç
`verify/verify-report.md` dosyasındadır. Proje klasöründeki `reference/<Ekran>.png`
resimleriyle de karşılaştırır.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| `p2fx` garip bir Python hatası veriyor | `unset PYTHONPATH` |
| `hata var; hiçbir şey yazılmadı` | `p2fx lint` çıktısındaki hataları düzeltin |
| `Tasarımda ekran bulunamadı` | Board'ları `screen:Ad` yapın ya da `p2fx.yaml` ile rol verin |
| Yazı tipi farklı görünüyor | TTF dosyalarını `p2fx.yaml`'ın yanındaki `fonts/` klasörüne koyup yeniden üretin |
| `Unable to open DISPLAY` | Masaüstü oturumundaki bir terminalden çalıştırın |

## Geliştirme

Testler ve mimari için [CLAUDE.md](CLAUDE.md), tam tanım için [SPEC.md](SPEC.md).
İnternetsiz bilgisayara kurulum paketi henüz hazır değil (Stage 11).
