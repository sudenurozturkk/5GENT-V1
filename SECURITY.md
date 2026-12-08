# Güvenlik politikası

## 5GENT'in kendisinde bir açık bulursanız

Lütfen herkese açık issue **açmayın**. GitHub'daki **Security → Report a vulnerability** (özel güvenlik bildirimi)
yolunu kullanın; bu yol kapalıysa depo sahibine GitHub profili üzerinden ulaşıp güvenli bir kanal isteyin.

Bildirimde şunlar yardımcı olur: etkilenen dosya/işlev, tekrar üretme adımları, beklenen ve gözlenen davranış,
kullandığınız yalıtım seviyesi (`FIVEGENT_YALITIM`) ve platform.

Hedeflenen yanıt süreleri (gönüllü bir projedir, garanti değildir): ilk yanıt 7 gün, değerlendirme 30 gün.

### Kapsam
- Model üretimli kodun yalıtımdan kaçması (dosya sistemi, ağ, süreç, gizli değer erişimi)
- Kanıt kapılarının (K1/K2/D1/D2/Y1/Y2) atlatılması ya da sonuçların sahte "doğrulandı" sayılması
- Arayüz (`fivegent/arayuz`) üzerinden XSS, CSRF, yol kaçışı, komut enjeksiyonu
- Model sağlayıcıya ya da günlüklere gizli değer sızması

Tehdit modeli ve bilinen/kabul edilen riskler: [`docs/guvenlik/TEHDIT-MODELI.md`](docs/guvenlik/TEHDIT-MODELI.md).

### Kapsam dışı
- `FIVEGENT_YALITIM=kismi` ya da `kapali` ile bilerek zayıflatılmış yalıtımda görülen davranışlar (belgelenmiş risk)
- Docker'da yalıtım için gevşetilen güvenlik seçeneklerinin kendisi (bkz. `docs/KURULUM.md`)

## 5GENT'in üçüncü taraf yazılımda bulduğu açıklar

5GENT yalnız açık kaynak hedeflerde ve kendi yerel laboratuvarımızda çalışır; gerçek operatör ağına dokunmaz.
Bulgular **koordineli ifşa** ile ilgili projeye özel kanaldan bildirilir. Bildirim kapanana ya da düzeltme yayımlanana
kadar tetikleyici girdi, çökme dosyası ya da çalışan PoC bu depoya konmaz. Taslak bildirimler `docs/guvenlik/bildirim/`
altında tetikleyiciler çıkarılmış biçimde durur.
