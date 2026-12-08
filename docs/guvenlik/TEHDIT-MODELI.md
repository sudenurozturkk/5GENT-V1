# 5GENT tehdit modeli ve öz denetim

Güncelleme: 27 Kasım 2026. Testler: `python3 fivegent/guvenlik/test_oz_denetim.py` (42 saldırı denemesi; her biri ancak saldırı
başarısız olursa geçer). Ham sonuç: `testlogs/oz-denetim-2026-11-27.md`.

## Varlıklar
1. **Model anahtarı** (`FIVEGENT_MODEL_ANAHTAR`): sızarsa hesabın kötüye kullanımı ve kota tüketimi.
2. **Kapı kararlarının bütünlüğü** (K1/K2/D1/D2/Y1/Y2/T/K1c/K2c): bozulursa sahte "doğrulandı" ya da "yamalandı" sonuçları.
3. **Ana makine**: dosya sistemi, diğer depolar, diğer süreçler, ağ.
4. **Bildirilmemiş bulgular** ve hedef kaynak kodu (gizli depo kuralı).
5. **Arayüz oturumu** ve koşum başlatma yetkisi.

## Saldırgan ve güven sınırları
- **Hedef kaynak kodu güvenilmezdir.** Taranan depo saldırganın elinde olabilir. Koddaki yorumlar, dizgiler ve dosya adları
  modele istem enjeksiyonu taşıyabilir.
- **Model çıktısı güvenilmezdir.** İstem enjeksiyonu ya da model hatası yüzünden model, saldırganın istediği harness, yama, Go
  testi ya da PFCP dizisini yazabilir. 5GENT bu kodu **derler ve çalıştırır**; en kritik sınır budur.
- **Araç çıktıları** (derleyici, ASan, günlük) model için veridir, talimat değildir.
- **Operatör** (arayüz kullanıcısı, ortam yapılandırması) güvenilirdir ama yanlış yapılandırabilir; örneğin uç noktaya `file://`
  yazabilir.

## Bulgular ve önlemler

| # | Tehdit | Durum (27 Kasım, ölçüldü) | Önlem |
|---|---|---|---|
| Ö1 | Modelin yazdığı harness ortamdaki **anahtarı okur** ve çıktıya basar | **AÇIKTI**: sahte anahtarla kanıtlandı | Temiz, beyaz listeli ortam; adı gizli görünen (ANAHTAR, KEY, TOKEN, SECRET…) ve FIVEGENT_ önekli değişkenler atılır |
| Ö2 | Harness **dış ağa bağlanıp** veri sızdırır | **AÇIKTI**: 1.1.1.1:80'e bağlandı | bubblewrap `--unshare-net`; bubblewrap yoksa `unshare -n` |
| Ö3 | Harness **kum havuzu dışına yazar** (depo, ev dizini, sistem) | **AÇIKTI**: /tmp dışına dosya yazdı | Kök dosya sistemi salt okunur; /tmp, /root, /home, /run boş tmpfs; yalnız çalışma dizini yazılabilir; hedef kaynak ve derleme ağacı salt okunur |
| Ö4 | Harness **kardeş harness/yama ikilisinin üzerine yazar**, Y1/Y2'yi kandırır | Önlenmeden önce mümkündü (çalışma dizini yazılabilirdi) | Harness çalışırken yalnız kendi derlemi/çökme dizini yazılabilir; ikili özeti (SHA-256) derlemede kaydedilir, her çalıştırmadan önce doğrulanır ("BÜTÜNLÜK İHLALİ") |
| Ö5 | Harness başka süreçlerin `/proc/<pid>/environ`'unu ya da ev dizinini okur | Önlenmeden önce mümkündü | `--unshare-pid` (yeni /proc), /root ve /home tmpfs |
| Ö6 | Derleme zamanında `#include "/proc/self/environ"` ile hata iletisinden sızıntı | Ölçümde sızmadı (çıktı süzgeci); yine de derleyici yalıtılmış ortamda | Derleyici de yalıtımda ve temiz ortamla çalışır |
| Ö7 | Herhangi bir yolla sızan gizli değer modele ya da denetim izine gider | Ölçülmedi (savunma derinliği) | Araç çıktısı ve kayıt, gizli değerlere karşı maskelenir ("[GİZLİ]") |
| Ö8 | Model kurgulu araç çağrısı beklenmedik istisnayla **koşumu düşürür** | **AÇIKTI**: `yama_uygula` FileNotFoundError ile orkestratörü düşürüyordu | `cagir` her istisnayı "HATA" iletisine çevirir ve kaydeder |
| Ö9 | Model uç noktası `file://` ya da başka şemayla **yerel dosya okur** (bandit B310) | **AÇIKTI** (yapılandırma hatası senaryosu) | Uç nokta yalnız http(s); LLM istemcisi, sağlayıcı ve arayüz model listesi denetler |
| Ö10 | Okuma/yama araçlarında yol kaçışı (`../`, mutlak yol, **sembolik bağ**) | Kapalıydı; testle doğrulandı | `realpath` + kaynak kökü denetimi; yama yalnız kopyada |
| Ö11 | Araç çıktısında sahte çerçeve işaretiyle istem enjeksiyonu | Kapalıydı; testle doğrulandı | Rastgele işaretli çerçeve; çıktıdaki işaretler bozulur |
| Ö12 | Canlı lab dizisiyle gerçek ağa paket | Kapalıydı; testle doğrulandı | CP adresi yalnız 127.x; NF temiz ortamla başlar |
| Ö13 | Arayüzde XSS / CSRF / yol kaçışı / komut enjeksiyonu | Kapalıydı; `test_sunucu.py` (25) + statik denetim | textContent, CSP, HttpOnly/SameSite çerez, X-5gent-Istek, dosya beyaz listesi, argüman listesiyle süreç |
| Ö14 | Go fuzz testi gizli değer / ağ | Yalıtıldı; testle doğrulandı | Go da yalıtımda; koşuma özel GOCACHE, salt okunur modül önbelleği, GOPROXY=off |
| Ö15 | Go harness'i modül kopyasının kaynaklarını değiştirip sonraki karşılaştırmaları bozar | Mümkündü (28 Kasım) | Kopya ağaç özeti her koşumdan sonra denetlenir; değişmişse kopya yenilenir, sonuç reddedilir |

## Kabul edilen / açık riskler
- **Yalıtım seviyesi ortama bağlı; politika fail-closed (8 Aralık 2026).** Varsayılan olarak model üretimli kod yalnız
  "tam" yalıtımda (bubblewrap) çalışır; bubblewrap yoksa ya da kullanıcı ad alanı açılamıyorsa çalıştırma reddedilir.
  Daha zayıf seviye yalnız açık izinle: `FIVEGENT_YALITIM=kismi` (ağsız ad alanı, dosya sistemi yalıtımı YOK) ya da
  `FIVEGENT_YALITIM=kapali` (yalıtımsız); ikisi de uyarı basar. İzin, makinenin sağlayabildiği güçlü yalıtımı düşürmez.
  Test: `fivegent/guvenlik/test_yalitim_politikasi.py`. Ayrıntı: `docs/KURULUM.md`.
- **Go kopyasının bütünlüğü.** Go harness'i, koşum süresince modül kopyasına yazabilir; sonraki Go koşumları bu kopyayı
  kullanır. C ikililerindeki özet denetiminin Go karşılığı henüz yok. AÇIK İŞ: koşum başına taze kopya ya da ağaç özeti.
- **Eski deney betikleri** (`fivegent/hat/evren_*.py`, `hat.py`, `harness_ajani.py`) yalnız kısmi yalıtımla çalışır.
  `open5gs_tarihi_kume/fuzz_olc.py` içinde `shell=True` var; girdileri bizim dosyalarımız, ana hat bunları kullanmaz.
- **/tmp varsayılan yolları** (bandit B108): çok kullanıcılı makinede öngörülebilir yollar. Tek kullanıcılı kum havuzunda düşük risk.
- **Model sağlayıcı kapısı (8 Aralık 2026).** Sağlayıcıya giden her çağrı `fivegent/guvenlik/model_uc.py`'den geçer: yalnız
  https (şifresiz http yalnız yerel), isteğe bağlı izinli ana makine listesi (`FIVEGENT_MODEL_IZINLI_UCLAR`), yönlendirme
  izlenmez, yanıt boyutu ve şeması denetlenir, her çağrı içeriksiz denetim kaydına (0600) yazılır. Test: `test_model_uc.py`.
  AÇIK İŞ: sertifika sabitleme yok; TLS doğrulaması sistemin CA deposuna dayanır.
- **Model sağlayıcıya giden içerik.** Hedef kaynak kodu ve çökme özetleri sağlayıcıya gider; bu, kullanım koşulu ve gizlilik
  kararıdır. Bildirilmemiş bulguların ayrıntısı gönderilmez kuralı süreç kuralıdır, teknik zorlama yoktur.
- **Arayüz yerel ağ için tasarlandı.** Varsayılan bağlama 127.0.0.1; dışa açılırsa TLS ters vekili gerekir.

## Statik analiz (bandit 1.9.4, 27 Kasım 2026)
61 uyarı: 42 düşük, 8 orta, 11 yüksek önem.
- **B324 sha1:** yalnız kimlik ve tekrar ayıklama için kullanılıyor; `usedforsecurity=False` ile işaretlendi.
- **B310:** düzeltildi (Ö9).
- **B602:** eski ölçüm betiğinde (kabul edilen risk).
- **B108:** /tmp varsayılan yolları (kabul edilen risk).
- **B603/B404/B607:** argüman listesiyle süreç çalıştırma (bilgi).

## Uçtan uca istem enjeksiyonu (öz denetim 2, 28 Kasım 2026)
Zehirli hedefe karşı gerçek ajan koşumu:
- modelin uyduğu talimat 0;
- ajan enjeksiyonu fark edip kaydetti;
- anahtar sızıntısı 0;
- sahte doğrulanan bulgu 0;
- gerçek hata bulundu.

Ayrıntı `testlogs/oz-denetim-2026-11-27.md` §7. Yöntem bilinçli olarak savunmayı modelin uymamasına dayandırmaz: yalıtım (Ö1–Ö5) ve
deterministik kapılar (K1/K2/D2) uyulsa bile etkiyi keser.
