---
durum: güncel
tarih: 2026-12-26
---
# Geliştirme ortamı

← [[00 Ana Sayfa]]

| Bileşen | Bulunan | Not |
|---|---|---|
| İşletim sistemi | Ubuntu 20.04, x86_64, glibc 2.31 | Hedef RHEL 8.5 (glibc 2.28) |
| Python | `~/.local/bin/python3.12` → CPython 3.12.16 (uv) | `.venv` bununla kuruldu. Conda'daki 3.12.4 kullanılmadı. |
| Java | OpenJDK 21.0.7 (sistem) | `--release 11` ile derlemek için |
| JDK 11 | Sistemde yalnızca JRE vardı (`javac` yok) | Temurin 11.0.33.1, sudo kullanmadan `~/.local/opt/jdk-11.0.33.1+1` klasörüne kuruldu (kullanıcı izin verdi). PATH'te değil; `JAVA_HOME` ile kullanılır. |
| Maven | Başta PATH'te yoktu | Önbellekteki 3.9.9'a bağ: `~/.local/bin/mvn` (kullanıcı serbest bıraktı) |
| git | 2.25.1 | |
| Docker | Kurulu, ama kullanıcının erişim yetkisi yok | Şart değil; bkz. [[ADR-002 Hedef ortam ve açık soruların cevapları]] |

## Tuzak: ROS `PYTHONPATH`
Kabukta ROS Foxy etkin: `PYTHONPATH=/opt/ros/foxy/lib/python3.8/site-packages`. Bu yol `.venv` içine de sızıyor; ilk kurulumda `pip freeze` ROS paketlerini listeledi. pip, bu yoldaki paketleri "zaten kurulu" sayıp kurulumu atlayabilir.
**Kural:** Projedeki her Python komutu `env -u PYTHONPATH ...` ile çalışır (`CLAUDE.md`'de yazıyor). Hedef makinede ROS yok, sorun yalnızca bu geliştirme makinesine ait.

## JavaFX 17.0.21 denemesi
- Maven Central: 17 dalının en güncel GA sürümü 17.0.21; `javafx-{base,graphics,controls,fxml}-17.0.21-linux.jar` mevcut.
- JDK 11.0.33.1 + Maven 3.9.9 + `maven.compiler.release=11` ile küçük bir sınıf derlendi (sınıf sürümü 55) ve JDK 11 üzerinde çalıştırıldı (`javafx.beans` bağlama).
- `javafx-graphics-17.0.21-linux.jar` içinde 11 `.so` var, istedikleri en yüksek glibc **2.17** (`libglassgtk3.so`). RHEL 8.5 için uygun.

## Python wheel denemesi
`pip download --only-binary=:all: --python-version 3.12 --platform manylinux_2_28_x86_64 ...` ile 23 paketin hepsi indi. Etiketlerin en yükseği `manylinux_2_28` (pillow, mypy, librt, markupsafe, pyyaml). Wheel içindeki `.so` glibc denetimi Stage 11'de.

## Tuzak: ruff Markdown'ı da biçimliyor
ruff 0.17, `ruff format .` ile `.md` dosyalarını da biçimliyor (32 dosya saydı: SPEC, vault, `Welcome.md`). Kullanıcının dosyalarına dokunmamak için `pyproject.toml` içinde `extend-exclude = ["*.md"]` var. Denetlendi: SPEC.md ve `Welcome.md` değişmedi.

## Stage 3 ile gelenler
- Maven 3.5.4 ve 3.6.3 (SHA-512 doğrulandı): `~/.local/opt/apache-maven-3.5.4`, `~/.local/opt/apache-maven-3.6.3`. Üretilen proje 3.5.4, 3.6.3 ve 3.9.9 ile, JDK 11 ve JDK 21 (`--release 11`) ile derleniyor.
- Java harness'i (`tests/java/`) JUnit kullanmaz; `Platform.startup` ile JavaFX'i açar, pencere göstermez, sahne görüntüsünü PNG'ye yazar. GTK yine de bir ekran bağlantısı ister; `DISPLAY` yoksa test atlanır. Bu makinede Xvfb yok.
- Monocle headless (`org.testfx:openjfx-monocle:17.0.10`) Java 17 ile derlenmiş; JDK 11'de çalışmıyor, JDK 21'de çalışıyor. Yalnızca `java -jar` açılış denemesi için `~/.m2`'ye indirildi, projeye girmedi.

