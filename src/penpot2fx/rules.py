"""`p2fx rules`: design rules for the model that draws in Penpot (SPEC Ek A + ADR-005)."""

from __future__ import annotations

from typing import Final

from penpot2fx.naming import Role

_ROLE_LIST: Final = ", ".join(
    r.value for r in Role if r not in (Role.SCREEN, Role.DIALOG, Role.STATUS, Role.SWITCH)
)

RULES: Final = f"""\
Bu tasarım otomatik olarak JavaFX uygulamasına dönüştürülecek. Şu kurallara uy:

1. Her ekran sayfanın en üst seviyesinde ayrı bir board olsun. Adı "screen:Login"
   biçiminde olsun. Açılır pencereler "dialog:ConfirmDelete" olsun.
2. Etkileşimli ve verisi değişen her öğeyi "rol:kimlik" biçiminde adlandır.
   Roller: {_ROLE_LIST}.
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
13. Canlı durum göstergelerini "status:kimlik" olarak adlandır (örnek: status:pump).
    Bir bileşen yap ve her durumu State özelliğiyle varyant olarak çiz: State=On,
    State=Off, State=Fault gibi. Basınca komut gönderecekse adına {{clickable}} ekle:
    "status:pump {{clickable}}".
14. Kaydırmalı açma/kapama anahtarlarını "switch:kimlik" olarak adlandır
    (örnek: switch:valve). State=On ve State=Off varyantlarını çiz; bekleme görünümü
    için State=Pending eklenebilir.
15. Sürekli değişen sayısal değerleri "label:kimlik {{format=...}}" olarak adlandır;
    biçim Java String.format kalıbıdır: "label:pressure {{format=%.1f bar}}".
    Metnine örnek bir değer yaz.
16. Hataların gösterileceği metni her ekranda "label:errorMessage" olarak adlandır.
"""


def render_rules() -> str:
    return RULES
