---
durum: kabul
tarih: 2026-12-26
---
# ADR-002 Hedef ortam ve açık soruların cevapları

SPEC Bölüm 13'teki sorular 2026-12-26'da kullanıcıya soruldu.

| Soru | Cevap | Kaynak |
|---|---|---|
| İşlemci | x86_64 | Kullanıcı |
| JDK 11 ve Maven hedefte var mı? | İkisi de kurulu. **Maven taşınmayacak.** | Kullanıcı |
| Penpot sürümü | Bilinmiyor (web üzerinden kullanılıyor) → üç düzen de desteklenir | Varsayılan |
| JavaFX 17 olur mu? | Evet, 17. Gerekirse kullanıcı kendisi taşır. | Kullanıcı |
| Maven mi Gradle mı? | Maven | Kullanıcı |
| İş yerinden küçük dosya çıkarılabilir mi? | **Hayır.** Sürüm 2 ve 3 düzeni yapay dosyayla sınanır. | Kullanıcı |
| Java paket adı | Karar bana bırakıldı → `com.example.myapp` (p2fx.yaml örneğinde; kullanıcı değiştirir) | Ben |
| Ana pencere boyutu değişebilir mi? | Evet | Kullanıcı |
| Hedefteki Java sürümü | 11 (doğrulandı) | Kullanıcı |
| Hedefteki Maven sürümü | **Bilinmiyor** | Kullanıcı |
| Docker hedefte kullanılsın mı? | Tercih edilmiyor. Yalnızca Python + taşınan wheel'ler | Kullanıcı |
| Uygulamanın gerçek zaman hedefi | 30 Hz / 30 FPS yeterli | Kullanıcı |
| İş yerinde kurumsal Maven deposu var mı? | **Evet.** `maven-repo/` taşınmayacak | Kullanıcı |
| Geliştirme makinesinde Maven | Serbest bırakıldı → `~/.local/bin/mvn` (önbellekteki 3.9.9'a bağ) | Kullanıcı / ben |

## SPEC'ten sapmalar
- **Maven arşivi:** SPEC 9.3 "hedefte Maven yoksa diye Maven'ın arşivi de pakete eklenir" diyor. Hedefte Maven olduğu için varsayılan olarak eklenmeyecek; Stage 11'de `pack.py` için isteğe bağlı seçenek olarak düşünülecek. `maven-repo/` (eklentiler, JavaFX jar'ları) yine taşınır, çünkü hedef internetsiz.
- **`maven-repo/` taşınmıyor:** SPEC 9.3 ve 9.4 bu klasörü pakete koyuyordu. İş yerindeki kurumsal Maven deposu bağımlılıkları sağlayacak. Taşıma paketinde yalnızca Python tarafı (`wheel/`, kaynak, betikler) kalır. `pack.py` için `--with-maven-repo` seçeneği yedek olarak düşünülür (kurumsal depoda JavaFX 17.0.21 ya da bir eklenti bulunmazsa).
- **JavaFX sürümü:** 17.0.21 (Maven Central'da 17 dalının en güncel GA yaması, linux jar'ları mevcut). → `src/penpot2fx/versions.py`

## Maven sürüm riski
Hedefin Maven sürümü bilinmiyor. RHEL 8'in kendi Maven paketleri eski olabilir (3.5 ya da 3.6 dalı; tam sürüm doğrulanmadı). Yeni eklenti sürümlerinin çoğu en az Maven 3.6.3 ister. Karar: üretilen projenin eklentileri **Maven 3.5.4 ile de çalışacak** sürümlerden seçilir; Stage 3'te burada Maven 3.5.4, 3.6.3 ve 3.9.9 ile derlenerek sınanır. Kullanıcı `mvn -version` çıktısını getirince daraltılır.

## Kurumsal depo riski
Kurumsal depo Maven Central'ı yansıtmıyorsa ya da JavaFX'i içermiyorsa derleme iş yerinde kırılır. Kullanıcı iş yerinde şununla sınayabilir: `mvn dependency:get -Dartifact=org.openjfx:javafx-controls:17.0.21:jar:linux`. Üretilen pom yalnızca Maven Central'daki eserleri ve az sayıda, yaygın eklentiyi kullanır.

## Docker
Hedefte gerekmiyor: araç saf Python, bağımlılıklar wheel olarak taşınıyor, JDK 11 ve Maven hedefte var. Docker yalnızca bu geliştirme makinesinde, RHEL 8 benzeri ağı kapalı bir sınama ortamı için düşünülebilir (Stage 11). Bu makinede kullanıcının Docker'a erişim yetkisi yok. Gerekirse kullanıcı `sudo usermod -aG docker $USER` ile yetki verebilir; şart değil.

## Risk
Gerçek bir sürüm 2 / 3 dosyası hiç gelmeyecek. Yapay dosya üreticisi SPEC 2.1-2.2'ye ve Penpot kaynak koduna dayanmak zorunda. Çelişki gerçek kullanımda ortaya çıkarsa kullanıcı hata mesajını (dosyayı değil) getirebilir.
