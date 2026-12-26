# SPEC: penpot2fx

Penpot tasarımını (`.penpot`) MVVM mimarisinde, Java 11 ile çalışan bir JavaFX projesine dönüştüren komut satırı aracı.

- **Bu dosyanın okuru:** Claude Code. "Sen" diye hitap edilen odur; "kullanıcı" projenin sahibidir.
- **Dil:** Kullanıcıyla konuşma, vault notları ve commit açıklamaları Türkçe. Kod, tanımlayıcılar ve üretilen Java İngilizce.
- **Bağlayıcılık:** "Zorunlu" yazan maddeler değişmez. Diğerlerinde daha iyi bir yol bulursan karar notu (ADR) yazıp uygulayabilirsin.

---

## 0. İlk oturumda yapacakların

Sırayla:

1. Bu dosyanın tamamını oku.
2. Ortamı incele: işletim sistemi, `python3.12`, `java`, `mvn` ve `git` sürümleri, Obsidian vault'un yeri (`.obsidian/` klasörünü ara), `samples/` içinde `.penpot` dosyası olup olmadığı.
3. Bölüm 13'teki açık soruları kullanıcıya **tek seferde** sor. Cevap gelmeyenlerde oradaki varsayılanı kullan ve bunu vault'a yaz.
4. `CLAUDE.md` üret (Bölüm 12).
5. Vault iskeletini ve yol haritasını oluştur (Bölüm 11).
6. Stage 0'ı uygula, commit at, kullanıcıya özet geç.

Vault bulunamazsa ya da birden fazla varsa kullanıcıya sor; yeni vault açma.

---

## 1. Amaç

Kullanıcı iş yerinde bir yapay zekâ modelini MCP ile Penpot'a bağlayıp ekran tasarlatıyor. Bu tasarımı çalışan bir JavaFX uygulamasına çevirmek istiyor.

```
Yapay zekâ + MCP -> Penpot -> tasarim.penpot -> [penpot2fx] -> JavaFX projesi (MVVM)
```

**Başarı tanımı:** Kullanıcı Penpot'tan indirdiği dosyayı araca verir. Çıkan proje, backend hiç yokken, sahte (mock) veriyle açılır, ekranlar gezilir, butonlar tepki verir. Tasarım değişince araç yeniden çalıştırılır ve **elle yazılmış kod kaybolmaz**.

### Zorunlu gereksinimler

| No | Gereksinim |
|---|---|
| G1 | Girdi, Penpot'un dışa aktardığı `.penpot` dosyasıdır. Dönüştürme sırasında Penpot'a, MCP'ye veya internete bağlanılmaz. |
| G2 | Çıktı Java 11 ile derlenir ve çalışır. |
| G3 | Çıktı MVVM'dir: View, ViewModel ve Model/servis sözleşmesi ayrıdır. |
| G4 | Frontend, backend olmadan çalışır ve geliştirilebilir. |
| G5 | Backend de JavaFX olmadan derlenir ve test edilir. Yalnızca eylem sözleşmesini (Java arayüzleri ve veri sınıfları) bilir; ekran, buton, renk veya JavaFX tipi bilmez. |
| G6 | FXML, CSS, `onAction` bağları, ViewModel özellikleri ve backend arayüzleri otomatik üretilir. |
| G7 | Yeniden üretim elle yazılmış dosyalara dokunmaz. |
| G8 | Araç, internetsiz bir iş bilgisayarına taşınıp kurulabilir. |
| G9 | Dönüştürülemeyen hiçbir şey sessizce atlanmaz; hepsi raporlanır. |

### Kapsam dışı

- JavaFX'ten Penpot'a geri dönüşüm
- Gerçek backend iş mantığı üretmek
- Figma, SVG veya HTML girdisi
- Aracın kendisi için grafik arayüz
- Dönüştürme sırasında yapay zekâ çağrısı. Aynı girdi her zaman bayt bayt aynı çıktıyı vermelidir.

---

## 2. `.penpot` formatı hakkında doğrulanmış bilgiler

Buradaki bilgiler Aralık 2026'da Penpot'un kaynak kodundan (2.21 geliştirme sürümü) ve `@penpot/library` 1.3.0 ile üretilen gerçek bir dosyadan çıkarıldı. Format değişebilir. Kullanıcının gerçek dosyasıyla çelişen bir şey görürsen **dosya haklıdır**; farkı vault'a yaz.

Resmî belge: <https://help.penpot.app/technical-guide/developer/data-model/penpot-file-format/>

### 2.1 Üç farklı iç düzen var

`.penpot` bir ZIP'tir. Kökteki `manifest.json` içindeki `version` alanı düzeni belirler:

| `version` | Şekiller nerede | Not |
|---|---|---|
| 1 | `files/{fileId}/pages/{pageId}/{shapeId}.json` | Her şekil ayrı dosya, bütün alanlar yazılı |
| 2 | `files/{fileId}/pages/{pageId}/chunks/{i}.json` | Yeni sürümlerin varsayılanı. JSONL: her satır `[id, shape]`. |
| 3 | `.../chunks/{i}.json.zstd` | 2 ile aynı ama zstd sıkıştırmalı. Sunucu ayarıyla açılır. |

**Üçünü de okumak zorunlu.** Kullanıcının Penpot sürümü bilinmiyor.

Sürüm 2 ve 3'ün diğer farkları:

- Sayfa dosyasındaki `chunks` alanı parça sayısını verir. Eski bazı paketlerde şekiller doğrudan sayfa dosyasının içinde olabilir.
- `components`, `colors`, `typographies`, `media`, `thumbnails` ve kökteki `objects` de paketlenir: `components.json` içinde `{"chunks": n}`, veriler `components/chunks/{i}.json[.zstd]` içinde `[key, value]` satırları.
- Tanınmayan sıkıştırma uzantısında dosya adını söyleyen açık bir hata ver.

Ayrıca:

- **Eski ikili dosyalar:** Eski `.penpot` dosyaları ZIP değildir (`01 0b 1a 86 50 63` baytlarıyla başlar). Destekleme; "Penpot'a yeniden aktarıp yeni biçimde dışa aktar" diyen açık bir hata ver.
- **Çok dosyalı paket:** Bağlı kitaplıklar aynı pakette gelebilir (`manifest.files` birden fazla olur). Bileşenleri `componentFile` ile doğru dosyada ara. Hangisinin ekranları üreteceği belirsizse `--file` iste.

### 2.2 Sürüm 2 ve 3'te yazılmayan alanlar

Okuyucu bunları geri doldurmalı. Böylece aracın geri kalanı düzen farkını hiç bilmez:

| Eksik alan | Doldurulacak değer |
|---|---|
| `id` | Satırdaki anahtar |
| `transform`, `transformInverse` | Birim matris `{a:1,b:0,c:0,d:1,e:0,f:0}` |
| `selrect`, `points` | `x, y, width, height` üzerinden hesapla |
| `rotation` | 0 |
| `opacity` | 1 |
| `blendMode` | `normal` |
| `hidden`, `blocked`, `locked`, `collapsed`, `fixedScroll`, `proportionLock` | `false` |
| `showContent`, `hideInViewer`, `hideFillOnExport` (frame) | `false` |
| `maskedGroup` (group) | `false` |
| `r1..r4` (rect, image, frame) | 0 |
| `layoutItemAbsolute` / `layoutItemZIndex` | `false` / 0 |
| `layoutItemMargin` | `{m1:0,m2:0,m3:0,m4:0}` |
| `fills`, `strokes`, `shadow`, `interactions`, `exports`, `grids`, `touched` | `[]` |
| `shapes` (frame, group, bool) | `[]` |
| `appliedTokens` | `{}` |
| `constraintsH`, `constraintsV` | Ebeveyni kök ise boş; `parentId == frameId` ise `left` / `top`; değilse `scale` / `scale` |
| `growType` | **Doldurma.** Yokluğu ile `fixed` farklı anlamdadır. |

Bu sürümlerde ondalıklar 4 haneye yuvarlanır. Karşılaştırmalarda tolerans kullan.

### 2.3 Şekiller

Tipler: `frame` (board), `group`, `rect`, `circle`, `path`, `text`, `image`, `bool`, `svg-raw`.

Dikkat edilecekler:

- **Koordinatlar mutlaktır.** `x` ve `y` sayfaya göredir, ebeveyne göre değil. Ebeveynin konumunu çıkar.
- `path` ve `bool` için `x`, `y`, `width`, `height` **null** gelir. `selrect` kullan. `content` alanı `[{"command":"move-to","params":{...}}, ...]` biçimindedir; komutlar `move-to`, `line-to`, `curve-to` (`c1x,c1y,c2x,c2y,x,y`), `close-path`.
- Ağaç `shapes` dizisiyle kurulur. Kök şeklin kimliği `00000000-0000-0000-0000-000000000000` değeridir.
- `shapes` sırası z-sırasıdır; son eleman en üsttedir. **Flex yerleşimde** `row` ve `column` için görsel sıra bu dizinin **tersidir**; `row-reverse` ve `column-reverse` için dizinin kendisidir. Üç gerçek dosyada, sırası konumdan ölçülebilen sarmasız flex kapsayıcıların 601'inin tamamı bu kurala uydu.
- Görseller çoğunlukla ayrı `image` tipi değil, `fillImage` dolgusudur. Zincir: `fillImage.id` -> `media` kaydı -> `mediaId` -> `objects/{mediaId}.{uzantı}`.
- Metin `content` ağacındadır: `root > paragraph-set > paragraph > metin parçaları`. `fontSize`, `fontWeight`, `lineHeight` **string** gelir.
- **Font dosyası pakette yoktur**; incelenen gerçek dosyaların hiçbirinde çıkmadı. Font adını raporla, dosyayı kullanıcıdan `fonts/` klasöründe iste.

### 2.4 Yerleşim, etkileşim, bileşen

- Yerleşim: `layout` (`flex` veya `grid`), `layoutFlexDir`, `layoutGap{rowGap,columnGap}`, `layoutPadding{p1..p4}` (üst, sağ, alt, sol), `layoutPaddingType` (`simple` ise p1 dikey, p2 yatay), `layoutAlignItems`, `layoutJustifyContent`, `layoutWrapType`, `layoutGridRows`, `layoutGridColumns`, `layoutGridCells`.
- Çocuk: `layoutItemHSizing` ve `layoutItemVSizing` (`fill`, `fix`, `auto`), min/max ölçüler, `layoutItemAlignSelf`, `layoutItemAbsolute`.
- Yerleşimsiz kısıtlar: `constraintsH` (`left`, `right`, `leftright`, `center`, `scale`), `constraintsV` (`top`, `bottom`, `topbottom`, `center`, `scale`).
- Etkileşim: `interactions[]`, `eventType` (`click`, `mouse-press`, `mouse-over`, `mouse-enter`, `mouse-leave`, `after-delay`), `actionType` (`navigate`, `open-overlay`, `toggle-overlay`, `close-overlay`, `prev-screen`, `open-url`), `destination`. Eylem tipi değişince eski alanlar silinmez; yalnızca o eylemin kullandığı alanları oku.
- Bileşen örneği: `componentId`, `componentFile`, `shapeRef`. Varyantlar bileşen kaydındaki `variantId` ve `variantProperties` ile gelir.
- Token'lar: `files/{fileId}/tokens.json`. Gerçek dosyalarda DTCG biçimindedir: en üstte set adları, yapraklarda `$value`, `$type`, `$description`. Değerler `{linear.300}` gibi başka token'a gönderme yapabilir; çöz, döngüyü yakala.

### 2.5 Tasarımda karar değiştiren iki kısıt

1. **Eklenti verisi (`pluginData`) dışa aktarmada silinir.** MCP ile şekle eklenen gizli meta veri dosyaya gelmez. Anlam taşıyan bilgi ya katman adında ya da ayrı ayar dosyasında olmalıdır.
2. **Katman adındaki `/` değişebilir.** Denemede `button/login` adı `button / login` oldu; `button:login` ve `button:login {x}` aynen kaldı. Bu yüzden adlandırma `:` kullanır. Okuyucu `button/login` ve `button / login` biçimlerini de kabul eder.

---

## 3. Tasarımdan anlam çıkarma

Bir dikdörtgen buton da olabilir, süs de. Araç bunu şu öncelikle belirler:

1. `p2fx.yaml` içindeki açık tanım
2. Katman adı (`rol:kimlik`)
3. Bileşen adı veya varyant özellikleri
4. Tahmin. Yalnızca öneri olarak rapora yazılır, varsayılan olarak uygulanmaz.

Rolü olmayan şekil dekoratif sayılır ve görünümü korunarak çizilir.

### 3.1 Adlandırma kuralı

`rol:kimlik` ve isteğe bağlı bayraklar: `rol:kimlik {anahtar=değer, ...}`

| Rol | JavaFX karşılığı | ViewModel'de üretilen |
|---|---|---|
| `screen` | FXML + View + ViewModel | Ekranın kendisi |
| `dialog` | Aynısı, modal açılır | Ekranın kendisi |
| `button`, `link` | `Button`, `Hyperlink` | Eylem metodu + `<id>Running` |
| `input`, `textarea` | `TextField`, `TextArea` | `StringProperty` |
| `password` | `PasswordField` | `StringProperty` |
| `checkbox`, `toggle` | `CheckBox`, `ToggleButton` | `BooleanProperty` |
| `radio` | `RadioButton` (`group=` bayrağı) | Gruba ait seçim |
| `combo`, `list`, `table` | `ComboBox`, `ListView`, `TableView` | `ObservableList<Row>` + seçim |
| `date`, `slider`, `progress` | `DatePicker`, `Slider`, `ProgressBar` | İlgili property |
| `label` | `Label`, metni değişken | `StringProperty` |
| `image` | `ImageView`, kaynağı değişken | `ObjectProperty<URI>` |
| `form` | Kapsayıcı | İsteğe girecek alanları gruplar |
| `include` | `fx:include` | Paylaşılan parça (menü, başlık) |

- Yalnızca tablodaki rolleri tanı; ad baştan sona `rol:kimlik` kalıbına uymalı. Penpot metin katmanını içeriğiyle adlandırır, bu yüzden `Colophon: Font: Poppins...` gibi iki nokta içeren adlar normaldir ve rol sayılmaz.
- Bir kontrolün içindeki düz metin onun metnidir (`button`) ya da yer tutucusudur (`input`).
- Aynı ekranda aynı kimlik iki kez geçerse hata.
- `label:errorMessage` ayrılmış bir kimliktir: ekranın üretilen `errorMessage` özelliğine bağlanır, ikinci bir özellik üretilmez.
- Kimlikler geçerli Java adına çevrilir. **Türkçe harfleri sabit bir tabloyla çevir** (`ı->i, İ->I, ş->s, ğ->g, ü->u, ö->o, ç->c`). Python `lower()` fonksiyonu `İ` harfinde iki karakter üretir, Java `toLowerCase()` ise Türkçe yerel ayarda `I` harfini bozar; üretilen Java'da `Locale.ROOT` kullan. Java anahtar kelimeleriyle çakışmayı da çöz.

### 3.2 Eylem türü

Her tıklanabilir öğe için:

| Durum | Tür | Sonuç |
|---|---|---|
| Penpot'ta `navigate`, overlay veya `prev-screen` bağı var | `navigation` | `Navigator` çağrısı, backend'e gitmez |
| Bağ yok | `backend` | Sözleşme arayüzüne metot eklenir |
| Yaml'da `kind: local` | `local` | Yalnızca ViewModel'de ezilecek metot |
| Yaml'da `kind: backend` ve `onSuccess` | `backend` + geçiş | Başarılı olunca ekrana gider |

Varsayılan istek alanları: butonun içinde bulunduğu en yakın `form`, yoksa ekrandaki bütün girişler. Varsayılan cevap boş bir sınıftır.

### 3.3 `p2fx.yaml`

Üretilen projenin kökünde durur ve **kullanıcınındır**. Araç yoksa ilk seferde yorumlu bir örnek oluşturur, sonra dokunmaz. Tasarımın ifade edemediği bilgiler buraya girer:

```yaml
project:
  groupId: com.example
  artifactId: myapp
  package: com.example.myapp
  javafxVersion: "17.0.x"      # Stage 0'da kesin sürüme sabitlenir
  startScreen: Login

fonts:
  Inter: fonts/

types:                          # ekranlar arası paylaşılan veri sınıfları
  Order: { id: long, customer: String, total: BigDecimal }

screens:
  Login:
    actions:
      login:
        kind: backend
        request: [username, password]
        response: { displayName: String }
        onSuccess: Dashboard
  Dashboard:
    load:                       # ekran açılınca çağrılır
      response: { orders: "List<Order>" }
    collections:
      ordersTable: { item: Order, source: orders }

overrides:                      # katman adını değiştirmeden rol verme
  "Dashboard/Rectangle 12": { role: button, id: refresh }
  "id:54ca7e5f-...": { role: screen, id: SalesDashboard }
```

Gerçek dosyalarda aynı ada sahip board ve katmanlar bulunur. Ad birden fazla şekle uyuyorsa ilkini seçme; adayları kimlikleriyle listeleyip hata ver.

Bilinmeyen anahtar, bilinmeyen ekran veya kimlik satır numarasıyla hata verir.

---

## 4. Üretilen JavaFX projesi

### 4.1 Modüller (zorunlu)

Maven çok modüllü proje. Bağımsızlık belgeyle değil, **derleme zamanında** sağlanır:

```
myapp/
├── pom.xml
├── p2fx.yaml                 kullanıcının
├── .p2fx/lock.json           aracın; git'e girer
├── contract/                 saf Java 11: arayüzler ve veri sınıfları
├── frontend/                 JavaFX: FXML, CSS, View, ViewModel
├── mock-backend/             sözleşmenin sahte uygulaması
├── backend/                  gerçek uygulamanın iskeleti
└── app/                      başlatıcı; modülleri birleştirir
```

| Modül | Bağımlılığı | Bağımlı olamayacağı |
|---|---|---|
| `contract` | yok | JavaFX, diğer hepsi |
| `frontend` | `contract`, JavaFX | `backend`, `mock-backend` |
| `mock-backend` | `contract` | JavaFX, `frontend` |
| `backend` | `contract` | JavaFX, `frontend` |
| `app` | hepsi | |

Bağımlılık eklenmediği için `backend` içinde `import javafx...` yazmak derlenmez. G5 böyle güvence altına girer.

### 4.2 Üretilen ve elle yazılan kod ayrımı (zorunlu)

Her ekran için "generation gap" kalıbı:

| Dosya | Konum | Sahibi | Yeniden üretimde |
|---|---|---|---|
| `LoginViewModelBase` | `src/main/generated` | Araç | Üzerine yazılır |
| `LoginViewModel` | `src/main/java` | Kullanıcı | Yoksa oluşturulur, varsa dokunulmaz |
| `LoginViewBase` | `src/main/generated` | Araç | Üzerine yazılır |
| `LoginView` | `src/main/java` | Kullanıcı | Yoksa oluşturulur |
| `LoginView.fxml`, `login.css`, `tokens.css` | `src/main/generated-resources` | Araç | Üzerine yazılır |
| `overrides.css` | `src/main/resources` | Kullanıcı | Yoksa oluşturulur, en son yüklenir |
| `LoginApi`, `LoginRequest`, `LoginResponse` | `contract/src/main/generated` | Araç | Üzerine yazılır |
| `MockBackend`, `RealBackend` | `src/main/java` | Kullanıcı | Yoksa oluşturulur |

- Üretilen her dosyanın başında `GENERATED by penpot2fx - DO NOT EDIT` notu bulunur.
- Ek kaynak klasörleri `build-helper-maven-plugin` ile tanıtılır.

### 4.3 Kod kalıbı

Aşağıdaki kalıp JDK 21 üzerinde `--release 11` ve JavaFX 11.0.11 ile derlenip çalıştırılarak denendi: üst sınıftaki `@FXML` alanları ve özel `initialize()` çalıştı, ViewModel arayüz açılmadan sınandı, `mock` ile `real` arasında geçiş yapıldı. Şablonları buradan türet. JDK 11 ve JavaFX 17 ile ayrıca doğrula.

**Sözleşme.** Yeni metotların varsayılan gövdesi vardır; böylece tasarıma buton eklenince mevcut backend derlenmeye devam eder:

```java
public interface LoginApi {
    default CompletionStage<LoginResponse> login(LoginRequest request) {
        return NotImplemented.stage("LoginApi.login");   // başarısız future döner
    }
}

public interface Backend {                                // ServiceLoader ile bulunur
    String id();                                          // "mock" veya "real"
    default LoginApi login() { return new LoginApi() { }; }
}
```

**ViewModel (üretilen).** `javafx.scene` import edilmez; yalnızca `javafx.beans` ve `javafx.collections`:

```java
public abstract class LoginViewModelBase {
    protected final LoginApi api;
    protected final Navigator navigator;
    private final Executor ui;                            // uygulamada Platform::runLater, testte Runnable::run

    // username, password, loginRunning, errorMessage property'leri ...

    public final void login() {
        if (loginRunning.get() || !canLogin()) { return; }
        loginRunning.set(true);
        errorMessage.set("");
        api.login(new LoginRequest(username.get(), password.get()))
           .whenComplete((r, e) -> ui.execute(() -> {
               loginRunning.set(false);
               if (e == null) { onLoginSuccess(r); } else { onLoginFailure(e); }
           }));
    }

    protected boolean canLogin() { return true; }
    protected void onLoginSuccess(LoginResponse response) { navigator.goTo(Screen.DASHBOARD); }
    protected void onLoginFailure(Throwable error) { errorMessage.set(describe(error)); }
}
```

**ViewModel (kullanıcının).** Yalnızca gereken kancalar ezilir:

```java
public class LoginViewModel extends LoginViewModelBase {
    public LoginViewModel(LoginApi api, Navigator navigator, Executor ui) { super(api, navigator, ui); }

    @Override protected boolean canLogin() { return !usernameProperty().get().isBlank(); }
}
```

**View (üretilen).** Bağlamadan ve eylemi iletmekten başka iş yapmaz:

```java
public abstract class LoginViewBase {
    protected final LoginViewModel viewModel;
    @FXML protected TextField username;
    @FXML protected Button login;

    protected LoginViewBase(LoginViewModel viewModel) { this.viewModel = viewModel; }

    @FXML private void initialize() {
        username.textProperty().bindBidirectional(viewModel.usernameProperty());
        login.disableProperty().bind(viewModel.loginRunningProperty());
        onViewReady();
    }
    @FXML private void onLoginAction() { viewModel.login(); }
    protected void onViewReady() { }
}
```

**Kurallar:**

- Backend çağrıları UI iş parçacığını asla bloklamaz. API metodunun eşzamanlı fırlattığı istisna da `onXFailure` metoduna düşer.
- View'lar constructor ile kurulur (`FXMLLoader.setControllerFactory`). Bağımlılık enjeksiyon kütüphanesi ekleme.
- Ekrandan çıkıldıktan sonra gelen cevap ekranı bozmamalı ve istenmeyen geçiş yapmamalıdır.
- Parola alanları loglanmaz, `toString()` içine girmez.
- Metinler `messages.properties` dosyasına çıkar, FXML'de `%login.title` biçiminde kullanılır. Dosyalar UTF-8'dir.
- `app` içindeki `main`, `Application` sınıfından türemeyen ayrı bir `Launcher` sınıfındadır.
- `module-info.java` üretme; classpath kullan.
- Üretilen kod Java 11'de kalır: `record`, `switch` ifadesi, metin bloğu, `Stream.toList()` yoktur.

### 4.4 Backend seçimi

`-Dapp.backend=mock` (varsayılan) veya `real`. Seçilen bulunamazsa mevcutları listeleyen açık bir hata verir. `mock` örnek veriyi tasarımdaki metinlerden alır (tablodaki örnek satırlar gibi), kısa bir gecikme ekler ve `-Dapp.mock.fail=login` ile hata durumunu canlandırabilir.

### 4.5 Sürümler

- Java: `maven.compiler.release=11`.
- JavaFX: varsayılan **17.0.x'in güncel yaması**. JavaFX 19'a kadar olan sürümler JDK 11 ister, 20 ve sonrası JDK 17 ister; 17 ise uzun süreli destek alan daldır. JavaFX 11 gerekirse `11.0.2` seçilebilir. Tek yerden, `p2fx.yaml` üzerinden değişir.
- Üretilen FXML ve CSS iki sürümde de çalışan ortak alt kümede kalır.

---

## 5. Dönüştürme kuralları

### 5.1 Yerleşim

| Penpot | JavaFX |
|---|---|
| Flex `row` / `column` | `HBox` / `VBox`, `spacing`, `padding`, `alignment` |
| Flex + `wrap` | `FlowPane` |
| `space-between`, `around`, `evenly` | Araya `Region` + `HBox.hgrow` / `VBox.vgrow` |
| Grid | `GridPane` + satır ve sütun kısıtları |
| Yerleşimsiz board | `AnchorPane`; `constraintsH/V` -> anchor değerleri |
| `fill` | `Hgrow/Vgrow=ALWAYS`, `maxWidth/Height=Infinity` |
| `fix` | `min = pref = max` |
| `auto` | `USE_COMPUTED_SIZE` |
| `layoutItemAbsolute` | `managed=false` + konum, ya da üst katman `AnchorPane` |
| `showContent=false` | Kırpma (`clip`) |

`center` ve `scale` kısıtlarının anchor karşılığı yoktur; küçük bir yardımcı sınıfla çöz ya da raporla. Yerleşimsiz board'lar pencere boyutuna uyum sağlamaz; `lint` bunu uyarır.

### 5.2 Stil

Stiller satır içi yazılmaz; ekran başına CSS dosyası üretilir. Token ve kitaplık renkleri `tokens.css` içinde `-color-primary: #0066cc;` olur.

Denenerek doğrulanan tuzaklar:

- **CSS değişkeni yalnızca renkte çalışır.** `-fx-padding: -space-md` çalışma anında `ClassCastException` uyarısı verdi ve padding 0 oldu. Boyut token'larını sayı olarak CSS'e göm.
- **JavaFX bilinmeyen özelliği sessizce yutar.** `-fx-letter-spacing` ne hata ne uyarı verdi. Üretilen özellikleri izinli liste ile denetle; `CssParser` ve `CssStyleHelper` uyarılarını testte hata say.

| Penpot | JavaFX | Kayıp |
|---|---|---|
| Çoklu dolgu | Katmanlı `-fx-background-color` | Sıra ters olabilir; sına |
| Doğrusal / dairesel gradyan | `linear-gradient` / `radial-gradient` | Elips gradyan yaklaşık |
| İç / orta / dış kenarlık | `-fx-border-insets` ile hizala | Yok |
| Kesikli kenarlık | `-fx-border-style: segments(...)` | Yok |
| Tek gölge | `dropshadow` / `innershadow` | `spread` ve `blur` anlamı farklı; görsel testle ayarla |
| Birden çok gölge | Java'da `Effect` zinciri veya iç içe düğüm | Raporla |
| Katman bulanıklığı | Java'da `GaussianBlur` | Yaklaşık |
| Arka plan bulanıklığı | Yok | Raporla |
| `hue`, `saturation`, `color`, `luminosity` karışımı | Yok | Raporla |
| Harf aralığı | Yok | Raporla |
| Satır yüksekliği | `lineSpacing` farkı hesaplanır | Yaklaşık |
| Zengin metin | `TextFlow` | Yok |
| Path, bool | `SVGPath` | Yok |
| Maske, `svg-raw` | Aşağıdaki yedek yol | Raporla |

**Yedek yol:** Çizilemeyen şekil için `assets/<kimlik>.png` veya `.svg` dosyasına bak. Yoksa yerini tutan kutu koy ve raporda kullanıcıdan o parçayı Penpot'tan dışa aktarmasını iste. Hiçbir durumda çökme.

**Fontlar:** `Font.loadFont` ile açılışta yüklenir. 500 ve 600 gibi ara ağırlıkları JavaFX güvenilir eşleştirmeyebilir; dosyanın bildirdiği aile adını kullan. Font yoksa sistem fontuna düş ve raporla.

### 5.3 Kontrol görünümü ve durumlar

- JavaFX'in varsayılan teması (Modena) tasarımı bozar. Rol verilen her kontrolde odak halkası, iç boşluk ve arka planı tasarıma göre sıfırla.
- Varyantlar pseudo-class olur: `State=Hover` -> `:hover`, `Pressed` -> `:pressed`, `Disabled` -> `:disabled`, `Focus` -> `:focused`, `Selected` -> `:selected`. Türkçe karşılıkları da tanı.
- Durum tasarlanmamışsa hafif bir varsayılan üret. Klavye odağı her zaman görünür kalmalı.

### 5.4 Gezinme

`Screen` enum'u ve `Navigator` arayüzü üretilir. `navigate` -> `goTo`, `prev-screen` -> `back`, overlay -> `openDialog` / `closeDialog`. ViewModel `Stage` veya `Scene` görmez. Geçiş animasyonları ilk sürümde yok sayılır ve raporlanır.

---

## 6. Yeniden üretim (zorunlu)

Tasarım defalarca değişecek. Aracın değeri burada belirlenir.

- `.p2fx/lock.json`, Penpot şekil kimliği ile üretilen Java adını ve üretilen dosyaların özetini tutar.
- **Üretilmiş dosya elle değiştirilmişse** (özet tutmuyorsa) dur, hangi dosya olduğunu söyle. `--force` ile devam et.
- **Katman adı değiştiyse** Java adını kendiliğinden değiştirme. Yeniden adlandırma olarak raporla; `--accept-renames` ile uygula. Elle yazılmış dosyada değişmesi gereken yerleri listele.
- **Eleman silindiyse** üretilen kod kalkar. Kullanıcının `@Override` metodu derleme hatası verir; bu istenen davranıştır. Rapor etkilenen dosyayı söyler.
- **Ekran silindiyse** kullanıcının dosyalarını silme, "sahipsiz" olarak listele.
- Yazma işlemi bütündür: önce geçici klasöre üret, tamamı başarılıysa yerine koy.
- Aynı girdi iki kez verilirse ikinci çalıştırmada `git diff` boş olmalı. Zaman damgası, rastgele kimlik ve sırasız küme çıktıya giremez.

---

## 7. Komutlar

```
p2fx inspect  tasarim.penpot                 Sayfa, ekran, rol ve token özeti
p2fx lint     tasarim.penpot                 Tasarım sorunları ve düzeltme önerileri
p2fx generate tasarim.penpot --out ../myapp  Üret veya güncelle
p2fx diff     tasarim.penpot --out ../myapp  Yazmadan neyin değişeceğini göster
p2fx verify   --out ../myapp                 Derle, testleri ve görsel karşılaştırmayı çalıştır
p2fx rules                                   Penpot'taki yapay zekâ için tasarım kuralları metni
```

- `lint --format prompt`, sorunları kullanıcının **Penpot'a bağlı modele yapıştırabileceği** talimat metni olarak verir. Tasarım döngüsü böyle kapanır.
- `generate` sonunda `p2fx-report.md` yazar: üretilen ekranlar, eylem ve backend metodu listesi, dönüştürülemeyenler, sıradaki işler.
- Mesajlar Türkçe; şekilden söz ederken sayfa, ekran ve katman adını verir.
- Çıkış kodları: 0 başarılı, 1 kullanıcı hatası, 2 uyarılı (`--strict` ile), 3 iç hata.

---

## 8. Aracın mimarisi

Python 3.12, `src/` düzeni, paket adı `penpot2fx`.

```
.penpot -> reader -> model -> analyzer -> IR -> generators -> writer -> proje
            (3 düzen)  (ham)   (rol, eylem)      (fxml, css, java, pom)  (lock)
```

- **reader** düzen farkını burada bitirir. ZIP'i `extractall` ile açma; yol taşması, dosya sayısı ve açılmış boyut sınırı koy.
- **model** ham Penpot verisidir. Bilinmeyen alanları koru, bilinmeyen değerde uyar.
- **IR** hedeften bağımsız ara temsildir: ekran, düğüm, yerleşim, stil, eylem, alan. **Generator'lar ham Penpot verisini görmez.**
- **generators** Java için Jinja2, FXML için XML kütüphanesi kullanır. Metinleri doğru kaçır; tasarımdan gelen metin Java, XML, CSS veya properties sözdizimini bozamamalı. FXML'de `%`, `$`, `@` ve `\` ile başlayan değerlere dikkat et.

Bağımlılıkları az tut. Öneri: `jinja2`, `pydantic`, `PyYAML`, `zstandard`, `Pillow`; geliştirme için `pytest`, `ruff`, `mypy`. Komut satırı için `argparse` yeterlidir.

---

## 9. Taşınabilirlik (zorunlu)

**Hedef makine: RHEL 8.5, x86_64 varsayılır, internet yok.** JavaFX ve diğer bağımlılıklar taşınır. Geliştirme makinesi farklı olabilir.

### 9.1 RHEL 8.5'in kısıtları

- **glibc 2.28.** Bundan yenisini isteyen hiçbir ikili çalışmaz. `manylinux_2_28` ve altı uygundur, `manylinux_2_34` değildir.
- **Python 3.12 hedefte kurulu** (kullanıcı bildirdi). Python taşınmaz. Sistemin kendi `python3` komutuna güvenme, her yerde açıkça `python3.12` kullan.
- **GTK 3 gerekir.** RHEL 8 yeterli sürümü (3.22) sunar ama kurulu olmayabilir. Kurulum betiği `gtk3` paketini denetlesin.
- **JDK 11** hedefte olmalı. `java -version` ve `javac -version` denetlensin; yoksa kullanıcıya bildir.

### 9.2 Python

- `.venv/` proje kökünde `python3.12 -m venv .venv` ile kurulur. **Kopyalanarak taşınmaz**; hedefte yeniden kurulur.
- Kurulum betiği önce `venv` ve `ensurepip` modüllerinin çalıştığını ve `sysconfig.get_platform()` değerini denetler. Eksikse neyin eksik olduğunu söyleyip durur.
- Bağımlılıklar `requirements.txt` ve `requirements-dev.txt` içinde tam sürümle sabitlenir; wheel dosyaları `wheel/` klasörüne iner (git'e girmez, taşıma paketine girer).

```
pip download --only-binary=:all: --python-version 3.12 --implementation cp \
  --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 \
  -d wheel -r requirements.txt -r requirements-dev.txt
```

Bu yol denendi: Bölüm 8'deki paketlerin tamamı indi, bir Linux makinesinde Python 3.12 ile ağa çıkmadan (`--no-index --find-links wheel`) kuruldu. İkililerin istediği en yüksek glibc 2.27 çıktı. Deneme RHEL 8.5 üzerinde yapılmadı. `fetch_wheels.py` bu glibc denetimini her seferinde yapmalı.

Geliştirme makinesi Linux değilse `pip download`, işletim sistemine bağlı koşulları indiren makineye göre değerlendirir ve paket atlayabilir. Bu durumda listeyi bir Linux ortamında (ör. RHEL 8 uyumlu bir container) doğrula.

### 9.3 JavaFX ve Maven

- JavaFX jar'ları işletim sistemine özeldir. Geliştirme makinesi ne olursa olsun `linux` sınıflandırıcılı olanlar taşınır (`-Djavafx.platform=linux`). Pakette yerel `.so` dosyaları bulunmalı ve glibc denetiminden geçmelidir.
- Maven eklentileri ve test kütüphaneleri de gerekir. `pack.py`, üretilen örnek projeyi boş bir yerel depoyla derleyip çalıştırarak `maven-repo/` klasörünü doldurur; hedefte `mvn -o -Dmaven.repo.local=...` kullanılır.
- Hedefte Maven yoksa diye Maven'ın kendi arşivi de pakete eklenir.
- Kullanıcı JavaFX'i kendisi SDK klasörü olarak getirirse `p2fx.yaml` içinde `project.javafxSdk: /yol/javafx-sdk` desteklenir.

### 9.4 Paketleme

- Betikler: `scripts/fetch_wheels.py`, `scripts/setup_offline.sh`, `scripts/pack.py`.
- `pack.py` tek bir `tar.gz` üretir: kaynak, `wheel/`, `maven-repo/`, kurulum betiği, SHA-256 listesi, kısa `KURULUM.md`.
- `setup_offline.sh` root yetkisi istemez, önce ön koşulları denetler, eksikleri topluca listeler, sonunda örnek bir projeyi üretip derler.
- Mümkünse RHEL 8 uyumlu, ağı kapalı bir container'da sına. Olmazsa bunu "Kullanıcıdan Beklenenler" notuna yaz.

---

## 10. Test ve yol haritası

### 10.1 Test

- **Örnek dosyalar:** Testler için küçük `.penpot` üreten bir Python yardımcı yaz. Aynı tasarımı 1, 2 ve 3 düzeninde üretsin; üçünün IR'ı aynı çıkmalı. `@penpot/library` 1.3.0 denemede yalnızca sürüm 1 üretti, bu yüzden 2 ve 3 için gerçek dosya da gerekir.
- **Açık örnek dosyalar:** `samples/public/` içinde, aşağıdaki tabloda. Git'e girmez, testler dosya yoksa atlanır.
- **Kullanıcının dosyası:** `samples/private/` içinde, git'e girmez. Gizli olabileceğini varsay; içeriğini vault'a veya teste kopyalama.
- **Altın çıktı:** Örnek tasarım için beklenen FXML, CSS ve Java depoda durur.
- **Derleme:** Üretilen proje gerçek `mvn` ile, Java 11 hedefiyle derlenir.
- **ViewModel testi:** JavaFX başlatılmadan çalışır. Her ekran için örnek test de üretilir.
- **Görsel test:** Ekran `mock` ile açılır, görüntüsü alınır ve `reference/<Ekran>.png` ile karşılaştırılır. Referansı kullanıcı Penpot'tan ya da resmî MCP sunucusunun `export_shape` aracıyla alır. Metin çizimi farklı olduğundan eşik belirle ve fark görselini rapora koy; piksel eşitliği bekleme.

Örnek dosyalar <https://github.com/penpot/penpot-files> deposundandır (CC BY 4.0). Hepsi **sürüm 1** düzenindedir ve `rol:kimlik` adları içermez:

| Dosya | İçerik | Ne için |
|---|---|---|
| `sales-dashboard-example-template.penpot` | 5 sayfa, 3211 şekil, 528 flex, 48 grid, 129 bileşen, overlay, gradyan, maske, gölge; 1800x1340 masaüstü ekranı | Ana örnek: okuma, yerleşim, stil, görsel test |
| `Prototype examples v1.2.penpot` | 657 şekil, token, `navigate`, overlay, görsel dolgular | Gezinme ve token |
| `Variant examples v1.penpot` | 1484 şekil, buton, giriş alanı ve kart varyantları, 1235 token uygulaması | Kontrol durumları |

SHA-256 başlangıçları sırayla `437f3564`, `0388c201`, `2844c5c9`. Ana örneğin ekranına `overrides` ile rol verilir. İçindeki grafikler vektör çizimdir; canlı grafik bileşenine çevirmek kapsam dışıdır, görünümleri korunur.

### 10.2 Aşamalar

Her aşama çalışan bir şey bırakır. Kabul ölçütleri sağlanmadan sonrakine geçme. Ayrıntılı görevlere sen böl.

| Stage | İçerik | Kabul ölçütü |
|---|---|---|
| 0. Temel | Yapı, `.venv`, lint, test, `CLAUDE.md`, vault, sürümlerin doğrulanması | `pytest` ve `p2fx --help` çalışır |
| 1. Okuma | Üç düzen, eksik alanlar, `inspect` | Aynı tasarımın üç düzeni aynı modeli verir. Üç açık örnek dosya hatasız okunur, şekil sayıları tabloyla tutar. |
| 2. Anlam | Roller, `p2fx.yaml`, eylemler, IR, `lint`, `rules` | Login örneğinde ekran, 2 giriş, 1 buton ve 1 backend eylemi bulunur |
| 3. **İnce uçtan uca dilim** | Tek Login ekranı: 5 modül, FXML, temel CSS, ViewModel, mock | `mvn` ile derlenir, açılır, buton mock'u çağırır. `backend` içine JavaFX import'u derlenmez. |
| 4. Yeniden üretim | Lock, `diff`, yeniden adlandırma, silme, elle değişiklik koruması | Bölüm 6'daki her durumun testi var |
| 5. Yerleşim | Flex, grid, kısıtlar, boyutlandırma, kaydırma | Örnekler üç pencere boyutunda beklenen konumda |
| 6. Stil | Dolgu, gradyan, kenarlık, gölge, metin, font, görsel, path, token | CSS uyarısı sıfır. Görsel fark eşiğin altında. |
| 7. Kontroller | Kalan roller, durumlar, varyantlar, Modena sıfırlama | Klavyeyle gezilebilir. Bütün durumlar görünür. |
| 8. Gezinme | `Navigator`, diyalog, `include` | Prototip bağları uygulamada çalışır |
| 9. Veri | Tablo, liste, `load`, yükleniyor / boş / hata durumları | Mock tabloyu doldurur. Backend olmadan her durum gösterilebilir. |
| 10. Doğrulama | `verify`, görsel karşılaştırma, rapor | Tek komutla sonuç ve fark görselleri |
| 11. Taşıma | `wheel/`, `maven-repo/`, `pack.py`, `setup_offline.sh` | Ağ kapalıyken temiz klasörde kurulup proje üretir ve derler; bütün ikililer glibc 2.28 ile çalışır |

Stage 3'ün erken gelmesinin nedeni, mimarinin yanlış çıkması hâlinde bunun az kod varken görülmesidir. Kullanıcı aracı Stage 3'ten sonra gerçek tasarımla denemeye başlayabilir; geri bildirimine göre 5-9 arasındaki sıra değişebilir.

### 10.3 Git

- Repo hazır (`git init` yapıldı); yeniden kurma. Commit'i anlamlı ve testleri geçen her adımda at.
- Biçim: `feat(reader): sürüm 2 parça okuma`. Aşama sonunda `stage-N` etiketi koy.
- `push`, geçmiş yeniden yazma ve kullanıcının commit'lenmemiş değişikliklerini silme yok.
- `.gitignore`: `.venv/`, `wheel/`, `maven-repo/`, `dist/`, `target/`, `samples/public/`, `samples/private/`, `__pycache__/`.

---

## 11. Obsidian vault

Vault, projenin hafızasıdır. Kullanıcı buradan ne yapıldığını ve sıradakini görebilmelidir. Mevcut notlara ve `.obsidian/` ayarlarına dokunma; her şeyi `penpot2fx/` klasöründe tut.

```
penpot2fx/
├── 00 Ana Sayfa.md          Durum, aktif aşama, bağlantılar
├── 01 Yol Haritası.md       Aşamalar, onay kutuları
├── Aşamalar/Stage 03 - İnce Dilim.md
├── Kararlar/ADR-001 Python seçimi.md
├── Bulgular/                Penpot ve JavaFX'te öğrenilenler
├── Kullanıcıdan Beklenenler.md
└── Günlük.md                Oturum başına birkaç satır
```

- Aşama notu: amaç, görevler (`- [ ]`), kabul ölçütleri, sonuç, ilgili commit'ler.
- **Kullanıcıdan Beklenenler**: senin bulamayacağın şeyler (gerçek dosya, font, referans görsel, sürüm bilgisi). Her birine neden gerektiğini ve gelene kadar neyi varsaydığını yaz.
- `[[bağlantı]]` ve `durum:` frontmatter kullan. Kod kopyalama, dosya yoluna gönderme yap.
- Oturum başında Ana Sayfa'yı ve aktif aşamayı oku; sonunda güncelle.

---

## 12. `CLAUDE.md` nasıl olmalı

Her oturumda okunacağı için kısa tut; yaklaşık 120 satırı geçme. Bu spec'i kopyalama, bağlantı ver.

İçermesi gerekenler:

1. Projenin iki cümlelik tanımı, `SPEC.md` ve vault yolu
2. Kurulum, test, lint ve çalıştırma komutları (gerçekten çalıştırılmış hâlleriyle)
3. Klasör haritası
4. Değişmez kurallar: üç düzen desteği, generator ham veri görmez, kullanıcı dosyasına yazılmaz, `contract` / `backend` / `mock-backend` içinde JavaFX yok, ViewModel'de `javafx.scene` yok, çıktı belirlenimci, Java 11 sözdizimi, sessiz atlama yok
5. Çalışma biçimi: aktif aşamayı oku, küçük adım, test, commit, vault güncelle
6. Bitti tanımı: test ve lint geçiyor, kabul ölçütü **çalıştırılarak** gösterildi, vault güncel
7. Ne zaman kullanıcıya sorulacağı

**Sor:** Üretilen kodun kullanıcıya bakan biçimi değişecekse, bir zorunlu gereksinim uygulanamıyorsa, yeni bir ağır bağımlılık gerekiyorsa.
**Sorma, karar ver ve ADR yaz:** İç yapı, kütüphane içi seçimler, test düzeni.

Stage durumunu `CLAUDE.md` içine yazma; vault'ta tut.

---

## 13. Açık sorular

**Cevaplananlar (yeniden sorma):** İş bilgisayarı RHEL 8.5, internetsiz ve Python 3.12 kurulu. JavaFX taşınacak. Açık örnek dosya `samples/public/` klasörüne konacak.

| Soru | Cevap yoksa varsayılan |
|---|---|
| İş bilgisayarının işlemcisi? | x86_64 |
| İş bilgisayarında JDK 11 ve Maven kurulu mu? | JDK 11 kurulu, Maven taşınır |
| İş yerindeki Penpot sürümü? | Bilinmiyor; üç düzen de desteklenir |
| JavaFX 17 kullanılabilir mi, 11 şart mı? | 17.0.x |
| Maven mi, Gradle mı? | Maven |
| İş yerindeki Penpot'tan küçük bir dosya dışa aktarılabilir mi? | Sürüm 2 ve 3 düzeni yapay dosyayla sınanır |
| Java paket adı? | `com.example.myapp` |
| Ana pencere boyutu değişebilir mi? | Evet |

---

## Ek A. Penpot'ta tasarım yapan yapay zekâya verilecek kurallar

`p2fx rules` komutunun çıktısı bu metinden türesin. Kullanıcı bunu araç bitmeden de Penpot'a bağlı modele verebilir; dönüşümün kalitesi en çok buna bağlıdır.

```
Bu tasarım otomatik olarak JavaFX uygulamasına dönüştürülecek. Şu kurallara uy:

1. Her ekran sayfanın en üst seviyesinde ayrı bir board olsun. Adı "screen:Login"
   biçiminde olsun. Açılır pencereler "dialog:ConfirmDelete" olsun.
2. Etkileşimli ve verisi değişen her öğeyi "rol:kimlik" biçiminde adlandır.
   Roller: button, link, input, password, textarea, checkbox, toggle, radio, combo,
   list, table, date, slider, progress, label, image, form, include.
   Örnek: button:login, input:username, table:orders, label:totalAmount.
   Kimlik İngilizce ve camelCase olsun, ekran içinde tekrar etmesin.
   Rol ile kimlik arasında "/" değil ":" kullan.
3. Buton ve giriş alanı tek bir board olsun; arka planı board'un dolgusu, yazısı
   içindeki metin olsun. Ayrı dikdörtgen ile metni üst üste koyma.
4. Bütün kapsayıcılarda flex veya grid yerleşim kullan. Boşlukları gap ve padding ile
   ver. Esnemesi gereken öğelerin genişliğini "fill" yap.
5. Birlikte gönderilen alanları ve butonunu "form:kimlik" adlı bir board içine koy.
6. Ekranlar arası geçişleri prototip bağlantısı (click, navigate) olarak ekle.
   Sunucu işlemi yapan butona bağlantı ekleme.
7. Renk, yazı tipi ve boşlukları token veya kitaplık öğesi olarak tanımla ve uygula.
8. Tekrarlanan parçaları bileşen yap. Durumları State özelliğiyle varyant olarak çiz:
   Default, Hover, Pressed, Disabled, Focus.
9. Tabloda bir başlık satırı ve 2-3 örnek satır çiz.
10. Kullanma: arka plan bulanıklığı, harf aralığı, maske, üst üste birden çok gölge;
    hue, saturation, color ve luminosity karışım modları.
11. Bilgiyi eklenti verisine (plugin data) yazma; dışa aktarmada kaybolur.
12. Bitirince katman ağacını gözden geçir. "Rectangle 12" gibi varsayılan ad taşıyan
    etkileşimli öğe kalmasın.
```

## Ek B. Örnek hedef

Stage 3'ün girdisi:

```
screen:Login            flex column, ortalı, gap 12, padding 24
├── "Hoş geldiniz"      düz metin
└── form:credentials    flex column, gap 12
    ├── input:username
    ├── password:password
    ├── button:login    "Giriş yap", p2fx.yaml: onSuccess: Dashboard
    └── label:errorMessage
screen:Dashboard        boş ekran, geçişi görmek için
```

Beklenen davranış:

1. `mock` ile açılır. Kullanıcı adı boşken butona basınca hiçbir şey olmaz (elle yazılmış `canLogin`).
2. Ad girip basınca buton kısa süre pasifleşir, ardından Dashboard açılır.
3. `-Dapp.mock.fail=login` ile hata metni görünür ve buton yeniden etkinleşir.
4. `-Dapp.backend=real` ile, backend henüz yazılmamışken, uygulama çökmez; "henüz uygulanmadı" mesajı görünür.
5. Tasarıma `button:forgotPassword` eklenip yeniden üretilince `LoginViewModel.java` değişmez, `LoginApi` yeni bir metot kazanır ve `backend` modülü derlenmeye devam eder.
