"""`p2fx rules`: design rules for the model that draws in Penpot (SPEC Ek A + ADR-005)."""

from __future__ import annotations

from typing import Final

from penpot2fx.naming import Role

_ROLE_LIST: Final = ", ".join(
    r.value for r in Role if r not in (Role.SCREEN, Role.DIALOG, Role.STATUS, Role.SWITCH)
)

RULES: Final = f"""\
Bu tasarım penpot2fx ile otomatik olarak çalışan bir JavaFX uygulamasına dönüştürülecek.
Dönüştürücü katman adlarını, bileşen varyantlarını, yerleşimi ve prototip bağlantılarını
okur. Görünümü istediğin gibi tasarla, ama yapıyı şu kurallara göre kur:

EKRANLAR
1. Her ekran sayfanın en üst seviyesinde ayrı bir board olsun ve "screen:Ad" diye
   adlandırılsın (screen:Login, screen:MainPanel). Board'un boyutu pencerenin ilk boyutudur.
2. Açılır pencereler (onay, ayar, seçim) ayrı bir üst düzey board olsun ve "dialog:Ad"
   diye adlandırılsın (dialog:ConfirmDelete). Diyaloğu bir ekranın kopyasının üstüne
   yapıştırma; ekranı tekrar çizme.
3. Bir ekranın farklı durumlarını (uyarı, boş, seçili, açık/kapalı) ayrı board ya da ekran
   kopyası olarak çizme. Durumlar bileşen varyantı (madde 12-14) ya da değişen metin
   (madde 9) olsun; değerleri uygulama verir.
4. Birden çok ekranda aynı olan parçalar (üst çubuk, yan menü) aynı bileşenin örneği olsun
   ve "include:header", "include:navigation" diye adlandırılsın.
5. Ekran ya da diyalog olmayan üst düzey board'lara (bileşen kitaplığı, notlar) rol yazma.

ADLANDIRMA
6. Etkileşimli ve değeri değişen her öğeyi "rol:kimlik" biçiminde adlandır. Kimlik İngilizce
   ve camelCase olsun, ekran içinde tekrar etmesin; rol ile kimlik arasında ":" kullan.
   Roller: {_ROLE_LIST}, status, switch.
   Örnek: button:login, input:username, table:orders, label:totalAmount, status:pump.
   Rol farklı olsa da kimlik farklı olsun: status:pump ve switch:pump birlikte olmaz;
   status:pump ve switch:pumpSwitch olur. Java anahtar sözcüğü (int, class) kimlik olmaz.
7. Değeri değişmeyen düz metin ve süslere rol verme.
8. Hataların gösterileceği metni her ekranda ve diyalogda "label:errorMessage" yap.
9. Değeri canlı değişen metinleri "label:kimlik {{format=...}}" olarak adlandır; biçim Java
   String.format kalıbıdır ("label:pressure {{format=%.1f bar}}"). Metnine örnek değer yaz.
   Değişen metin tek stilli olsun (tek yazı tipi, boyut, renk). Biçimde tek değer olsun:
   "%d OK / %d FAULT" yerine iki ayrı label kullan.

KONTROLLER VE DURUMLAR
10. Buton, giriş alanı, anahtar ve durum rozeti tek bir board olsun: arka planı board'un
    dolgusu, yazısı içindeki metin. Butonda en çok bir simge ve bir metin olsun; başka süs
    çizilmez. Giriş alanındaki metin yer tutucu (placeholder) olur.
    Bir kontrolün içine başka kontrol koyma (checkbox içinde status gibi); yan yana koyup
    rolsüz bir satır board'una al.
11. Tekrarlanan parçaları bileşen yap ve ekranlarda bileşenin örneğini (instance) kullan.
12. Etkileşim durumlarını "State" özelliğiyle varyant olarak çiz: State=Default, Hover,
    Pressed, Disabled, Focus. checkbox, toggle ve radio için seçili görünüşü ayrıca
    "Checked=true / Checked=false" varyantıyla çiz (State=Checked okunmaz).
    Radio düğmeleri aynı grupta ise adlarına grup ver: "radio:modeAuto {{group=mode}}".
13. Canlı durum göstergelerini "status:kimlik" yap (status:pump). Her durumu State
    özelliğiyle varyant olarak çiz: State=On, State=Off, State=Fault gibi; varyant adları
    uygulamadaki durum değerleri olur. Default, Hover, Pressed, Disabled ve Focus durum
    değeri sayılmaz; devre dışı cihaz için State=Offline kullan. Durumlar arasında yalnızca
    kutunun dolgusu, kenarlığı ve yazı rengi değişir; değişen yazıyı yanına label olarak koy.
    Basınca komut gönderecekse adına {{clickable}} ekle: "status:pump {{clickable}}".
14. Kaydırmalı açma/kapama anahtarlarını "switch:kimlik" yap (switch:valve). State=On ve
    State=Off varyantlarını çiz; komut beklenirken görünüş için State=Pending ekle.
15. Açılır listeyi "combo:kimlik" yap; görünen metin örnek bir seçim olsun. Seçenekler
    sabitse adına yaz: "combo:mode {{options=Otomatik|Manuel}}".

TABLO VE LİSTE
16. Tabloyu "table:kimlik" yap. İçinde alt alta satır board'ları olsun: ilk satır başlık,
    sonra 2-3 örnek satır. Her satırda hücre metinleri soldan sağa aynı kolon hizasında
    dursun. Hücreleri doğrudan tablonun içine koyma; tablonun adını (başlık yazısı) ve
    ayırıcı çizgileri tablonun dışına al. Başlık metinleri kolon adı olur;
    satırlardaki metinler örnek veri olur.
17. Listeyi "list:kimlik" yap. İlk satır bütün öğelerin şablonudur; değişen metinlerini
    "label:title", "label:detail" gibi adlandır. 1-2 örnek satır daha çizebilirsin.
    Satırların içine buton ya da giriş alanı koyma.
18. Birlikte gönderilen alanları ve butonunu "form:kimlik" adlı bir board içine koy.

YERLEŞİM
19. Bütün kapsayıcılarda flex ya da grid yerleşim kullan. Boşlukları gap ve padding ile
    ver; pencereyle esnemesi gereken öğelerin genişliğini/yüksekliğini "fill" yap. Mutlak
    konumlu serbest yerleşimi yalnızca süslerde kullan.

GEZİNME
20. Ekranlar arası geçişleri prototip bağlantısı olarak ekle: click → navigate (ekran),
    click → open overlay (diyalog; konum, karartma ve dışarı tıklayınca kapanma ayarları
    korunur), close overlay, previous screen, open URL (link).
21. Sunucuya komut gönderen ya da veri kaydeden butonlara bağlantı ekleme (onay butonları
    dahil). Yalnızca click olayı çevrilir; geçiş animasyonları çevrilmez.

STİL
22. Renk, yazı tipi ve boşlukları token ya da kitaplık öğesi olarak tanımla ve uygula.
23. Statik TTF/OTF dosyası bulunabilen yazı tipleri kullan; değişken (variable) yazı tipi
    kullanma. Görseller PNG ya da JPEG olsun; WebP kullanma. Değişen görseli "image:kimlik" yap.
24. Kullanma: harf aralığı, arka plan bulanıklığı, maske, bir şekilde birden çok dolgu ya
    da kenarlık, üst üste birden çok gölge, köşeleri farklı yuvarlatılmış kutular; hue,
    saturation, color ve luminosity karışım modları.
25. Bilgiyi eklenti verisine (plugin data) yazma; dışa aktarmada kaybolur.

BİTİRİNCE KONTROL ET
26. Tıklanınca bir şey yapan ama rol adı taşımayan katman kalmadı. "Rectangle 12" gibi
    varsayılan ad taşıyan etkileşimli öğe kalmadı. Aynı ekranda aynı kimlik iki kez yok.
27. Durum göstermek için overlay ile board değiştiren bağlantı, ekran kopyası ya da ayrı
    durum board'u kalmadı.
28. Her kapsayıcıda flex ya da grid var; butonlar ve satırlar tek board.
Yaptıklarını ekran ekran kısa bir liste olarak raporla.
"""


def render_rules() -> str:
    return RULES
