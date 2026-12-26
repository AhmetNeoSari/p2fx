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

## SPEC'ten sapmalar
- **Maven arşivi:** SPEC 9.3 "hedefte Maven yoksa diye Maven'ın arşivi de pakete eklenir" diyor. Hedefte Maven olduğu için varsayılan olarak eklenmeyecek; Stage 11'de `pack.py` için isteğe bağlı seçenek olarak düşünülecek. `maven-repo/` (eklentiler, JavaFX jar'ları) yine taşınır, çünkü hedef internetsiz.
- **JavaFX sürümü:** 17.0.21 (Maven Central'da 17 dalının en güncel GA yaması, linux jar'ları mevcut). → `src/penpot2fx/versions.py`

## Risk
Gerçek bir sürüm 2 / 3 dosyası hiç gelmeyecek. Yapay dosya üreticisi SPEC 2.1-2.2'ye ve Penpot kaynak koduna dayanmak zorunda. Çelişki gerçek kullanımda ortaya çıkarsa kullanıcı hata mesajını (dosyayı değil) getirebilir.
