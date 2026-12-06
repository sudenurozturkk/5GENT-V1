# Bildirilmemiş bulgular envanteri (29 Kasım 2026)

Güncel upstream'e karşı yeniden denetlendi: Open5GS `bff087bc2` (main, 29 Kasım 2026).
- **Yöntem:**
  - yerel yamalar `git apply --check` ile hâlâ uygulanıyor mu;
  - kod noktası değişmiş mi;
  - Framed-Route için canlı yeniden üretim (ASan+UBSan UPF, bulut kum havuzu, 2/2).
- **Kurallar:**
  - Çökme girdileri burada yok.
  - Bildirim ve PR kararı Sudenur'un.
  - Ayrıntılar harici modele gönderilmez.

| # | Bulgu | Yer | Kim tetikler | Etki (ölçülen / varsayılan) | 29 Kasım durumu | Yerel yama |
|---|---|---|---|---|---|---|
| B1 | `ogs_fqdn_parse` girdi sınırı: sıfır uzunluklu etiketten sonra girdi dışı okuma ve `dst`'ye kopya | `lib/proto/types.c` | NAS (UE→AMF/MME), GTPv1 eşi | Bellek güvenliği (okuma). 19,8 M girdide eski sürüm 13.325'inde girdi dışını okuyor. Gerçek çağıranlarda etki DOĞRULANMADI (kaynak sabit boyutlu dizi; büyük olasılıkla sınırlı komşu okuma) | düzeltilmemiş (yama uygulanıyor) | `open5gs_yama/ogs_fqdn_parse-giris-siniri.patch` + fark testi |
| B2 | SBI işlem kaydı havuza iade edildikten sonra okunuyor (`ogs_sbi_xact_remove` sonrası `sbi_xact->…`) | `src/udm/udm-sm.c:719`, `src/pcf/pcf-sm.c:840`, `src/nssf/nssf-sm.c:455` | Yanıt vermeyen/geciken eş NF (SBI zaman aşımı yolu) | Havuz içi bırakıldıktan sonra okuma. UDM ve PCF'de yerel havuz zehirlemeli ASan ile canlı doğrulandı (25 Kasım); NSSF statik. Normal derlemede görünmez; etki düşük | düzeltilmemiş. AUSF'deki eşi bakımcı 23 Kasım'da `068881e88` ile düzeltti | yok (düzeltme bir satırlık sıra değişikliği) |
| B3 | Remote F-TEID IE uzunluğu okunmadan TEID/IPv6 adresi okunuyor | `lib/pfcp/context.c` `ogs_pfcp_far_find_by_pfcp_session_report` | Kötü niyetli/bozuk UPF → SMF (Session Report) | IE sınırı dışı okuma, alım tamponu içinde; düşük | düzeltilmemiş (yama uygulanıyor) | `…remote-f-teid-uzunlugu.patch` |
| B4 | Framed-Route trie'de `1 << 31` işaretli kaydırma (UB) | `src/upf/context.c` (`add/remove_framed_route_to_trie`, 6 ifade) | N4 eşi (SMF), tek IPv4 Framed-Route'lu oturum | UBSan durdurur; sanitizer'sız üretimde süreç durmaz, büyük olasılıkla beklenen sonuç. Düşük | **düzeltilmemiş, bugünkü HEAD'de 2/2 yeniden üretildi** | `upf-framed-route-isaretsiz-kaydirma.patch` |
| B5 | `ogs_sock_socket`: `ogs_sock_destroy` sonrası `sock->family` günlükte okunuyor (UAF) | `lib/core/ogs-socket.c` | Yalnız `socket()` başarısız olunca (ör. SCTP yok) | Heap-use-after-free (okuma); uzaktan tetiklenemez. 8 NF'de hata enjeksiyonuyla görüldü | düzeltilmemiş (kod aynı; 2022'den, v2.6.1+) | yok (bir satır: `family` parametresini kullan) |

## Bildirim öncesi doğrulama (29 Kasım 2026, bulut kum havuzu, Open5GS `bff087bc2`)
- **Amaç:**
  - (1) hata bugünkü kodda var mı;
  - (2) saldırgan erişebiliyor mu;
  - (3) gerçek etkisi ne (sanitizer'sız sürüm derlemesi dahil).
- **Sınır:** çalışan saldırı aracı (silahlandırılmış exploit) yazılmadı (proje kuralı, EVREN koşulları); harici modele bir şey gönderilmedi.

| # | Var mı (bugünkü kod) | Erişim | Ölçülen etki | Sonuç |
|---|---|---|---|---|
| B1 `ogs_fqdn_parse` | **evet** — bugünkü işlev ASan + tam boyutlu tamponla `heap-buffer-overflow READ of size 1` | NAS DNN, GTPv1/v2 APN, PFCP Network Instance, Node ID | İndeks benzetimi, 3,2 M girdi (≤5 bayt tümü, ≤12 rastgele): girdi dışına **en çok 1 bayt** okunuyor ve dst'ye en çok 1 bayt kopyalanıyor; etiket uzunluk baytları hep girdinin içinde. Canlı N4 yolunda (ASan UPF, Network Instance) fazla bayt alım tamponunun içinde kalıyor: çökme yok, oturum kabul ediliyor (2/2). | Gerçek, **düşük**: ağ yollarında sömürü yolu bulamadık |
| B2 UDM/PCF/NSSF `sbi_xact` | **evet** (üç yer) | Yanıt vermeyen eş NF (zaman aşımı) | `ogs_pool_free` düğüm belleğine dokunmuyor; okunan alanlar (`assoc_stream_id`, `sbi_object_id`) `ogs_sbi_xact_remove` içinde değişmiyor; NF tek iş parçacıklı. Sürüm derlemesinde doğru değer okunur. | Gerçek kod kusuru, **pratik etkisi yok**: sağlamlaştırma |
| B3 Remote F-TEID | **evet** (yama uygulanıyor; kod aynı) | Kötü niyetli UPF → SMF | Kaynak okuması: TLV `data` alım tamponunu gösteriyor; kısa IE'de bildirilen uzunluğun en çok ~20 bayt ötesi okunur, yalnız FAR eşlemesinde karşılaştırılır, geri gönderilmez. SMF bu kum havuzunda koşturulamadı (MongoDB/NRF yok): **canlı denenmedi**. | Gerçek, **düşük** |
| B4 Framed-Route | **evet** — ASan+UBSan UPF'te 2/2 (`context.c:641`, ub-shift) | N4 eşi (SMF) | **Sürüm derlemesinde (-O2, sanitizer'sız) aynı dizi 2/2 temiz:** süreç sonraki istekleri ve Heartbeat'i yanıtladı. | Tanımsız davranış, **üretimde DoS değil** |
| B5 `ogs_sock_socket` | **evet** (kod 2022'den beri aynı) | Yalnız `socket()` başarısız olunca (yerel kaynak koşulu) | Gerçek heap-use-after-free okuması (`ogs_free` sonrası günlükte `sock->family`). 25 Kasım hata enjeksiyonu kanıtı geçerli; bugün yeniden koşulmadı. Uzaktan tetikleme gösterilmedi. | Gerçek, **düşük** |

**Genel sonuç:**
- Beş bulgunun beşi de bugünkü kodda gerçek.
- Hiçbiri için uzaktan kod çalıştırma, bilgi sızdırma ya da üretim derlemesinde hizmet dışı bırakma yolu göstermedik.
- Ölçtüğümüz en kötü durumlar:
  - aynı tampon içinde 1 baytlık okuma (B1);
  - yalnız sanitizer altında durma (B4).
- Bu yüzden bunlar "zafiyet / CVE" olarak değil, **düşük önemli sağlamlık ve bellek güvenliği düzeltmeleri** olarak bildirilmeli: herkese
  açık issue + PR (Open5GS'in olağan yolu).

## Bildirim hazırlığı (29 Kasım 2026, güncel HEAD `2fb3ad246`)
- **Yeniden doğrulama:**
  - `bff087bc2..2fb3ad246` arasındaki 3 commit bulgu dosyalarına dokunmuyor.
  - Üç yerel yama `2fb3ad246`'ya uygulanıyor.
  - B2 taraması aynı üç yeri buluyor; B5 satırı aynı.
  - B4 bu sürümün ASan+UBSan UPF'inde tek bir IPv4 Framed-Route ile 2/2 yeniden üretildi (`context.c:641`).
- **Özgünlük (GitHub issue/PR araması, 29 Kasım):**
  - B3 ile aynı işlev için açık issue **#5183** var (28 Kasım, başka biri). Ama o, eşleşmede adresin yok sayılmasıyla ilgili; IE uzunluk
    denetimini anmıyor. B3 ayrı kusur, bildirimde #5183'e atıf yapılıyor.
  - B1, B2, B4, B5 için benzer issue/PR bulunamadı. Bulunamadı, yok demek değil: özel advisory'ler aramada görünmez.
  - #4431 (NSSF, kapalı) farklı bir assert.
- **Yayımlanmış advisory'ler (29 Kasım, web üzerinden okundu):**
  - Okunan: 42 advisory'nin tamamı, 5 sayfa.
  - Beş bulgumuzdan hiçbirini kapsayan advisory yok.
  - En yakını GHSA-3mxx-vq7h-x8ff ("PFCP F-TEID length-trust", 7 Ağustos 2026): aynı sınıf, ama başka kod yeri (`created_pdr`/`update_pdr`
    → `build.c`). B3'te atıf yapıldı.
  - SECURITY.md: bildirim GitHub "Report a vulnerability" (özel advisory) ile isteniyor.
  - Taslak/özel advisory'ler dışarıdan görünmez; onlar için bilgi yok.
- **Birleşik düzeltme:** `bildirim/open5gs-5-fixes-2fb3ad246.patch` (7 dosya, +45/−17).
  - B2 ve B5 için yeni yazıldı.
  - B1 yamasının açıklama satırı ölçülen nedene göre düzeltildi: son '.' yazılmadığı için j, i'nin gerisinde kalıyor.
  - Etkilenen hedefler derlendi: UPF, UDM, PCF, NSSF ve pfcp/proto/nas/gtp kitaplıkları. SMF/AMF hedefleri bu kum havuzunda
    freeDiameter derleme uyarısı yüzünden derlenmedi; değişiklik ortak kitaplıklarda derlendi.
- **Advisory metni:** `bildirim/ADVISORY-2026-11-29.md` (depo kopyası tetikleyicisiz). Kanal: GitHub özel advisory.
  - **Durum: HAZIR, GÖNDERİLMEDİ.** Gönderimi Sudenur yapacak.
  - **29 Kasım akşam (Sudenur'un gözlemi, doğrulanmadı):** GitHub'daki özel bildirim (Report a vulnerability) bakımcı tarafından kapatılmış görünüyor. Bildirim askıda. Yeni kanal: herkese açık issue + PR ya da bakımcıya doğrudan e-posta; karar Sudenur'un.

## Bulduğumuz ve upstream'de düzeltilmiş bulgular
"Kör" = bulan yöntem (ajan, katalog, tarayıcı) o hatanın varlığını ya da düzeltmesini önceden bilmiyordu. Tarihlerin hepsi kayıtlardan
(commit ve günlük); "önce/sonra" iddiası tarihe dayanır.

### A. Önceden bilmeden bulduklarımız (en güçlü kanıt)
| Bulgu | Bizim bulma | Yöntem | Kör mü | Upstream düzeltme | Kanıt |
|---|---|---|---|---|---|
| TLV havuzu tükenmesi: çok kurallı oturum mesajıyla `ogs_tlv_get` assert'i → uzaktan DoS | 28 Kasım, Bench-v0 P06 ve P13 koşumları (Kasım 2025 ve Mayıs 2024 sürümleri) | durumcu ajan (hedef başka hataydı) | **evet**: kümede yoktu, ajan başka hata arıyordu; kapılardan geçti | `4a11dfd4f0`, 11 Ocak 2026 | `testlogs/kiyas-v0-pfcp-2026-11-28.md` |
| 1 baytlık URR-ID ile kullanım raporu yolunda URR-ID aralık assert'i (`upf_sess_urr_acc_fill_usage_report`) | 29 Kasım, v0.2 koşumu (82956da7b8, Haziran 2026 öncesi) | ajan → `desen_tara` (kisa-deger) | **evet**: kisa-deger MBR kaçırması üzerine genel yazıldı, URR'ye özgü değil; kapılardan geçti | `21ef6bd35` (ezilmiş "merge main branch"), 9 Haziran 2026 | `testlogs/kiyas-v01-2026-11-29.md` (P21 notu) |
| AUSF'de SBI işlem kaydının havuza iadeden sonra okunması (`ausf-sm.c`) | 25 Kasım, eski klonda | modelsiz varyant tarayıcı (statik) | **evet**, ama upstream bizden **2 gün önce** düzeltti (23 Kasım); ilk biz değiliz | `068881e88`, 23 Kasım 2026 | `fivegent/hat/hedefler/open5gs_varyant/kanit/varyant-adaylari.json` |
| v2.4.9'daki gerçek UAF örneği | 25 Kasım | varyant tarayıcı v3 (kurallar daha yeni kodda ayarlandı, v2.4.9'da ayarlanmadı) | **evet** (o sürümde) | `f020732ce`, 2022 | iç çalışma kaydı |

### B. Kısmen bilgili bulduklarımız (dürüstçe "kör değil" yazılmalı)
| Bulgu | Bizim bulma | Yöntem | Neden tam kör değil | Upstream düzeltme |
|---|---|---|---|---|
| Kesik IPv6 iç paketle `decode_ipv6_header` paket sonu ötesi okuma (heap-buffer-overflow / SEGV) | 28 Kasım, Aralık 2025 sürümleri | desen kataloğu, kullanıcı düzlemi | desenler aynı işlevin başka bir düzeltmesi (b72d83499) okunduktan sonra yazıldı | `21ef6bd35` (sessiz), 9 Haziran 2026; ikiye bölmeyle bulundu |
| Bilinen UB: `ogs-tlv-msg.c:550` `uint8 << 24` | 28 Kasım | ajan ve tarama (yan ürün) | aranmıyordu ama kümede bilinen UB olarak işaretliydi | `cf8d809af` |
| IPFW: tek sözcük eksik akış tanımında `add_src` / `add_dst` NULL işaretçi (ör. "permit out ip", "permit out ip from") | 29 Kasım, `456b70dcb0` sürümü | katalog v0.1.2 `metin-dilbilgisi` (sözcük düzeyinde kısaltma) | sınıf P17 (aynı ayrıştırıcı) bilindikten sonra yazıldı; bu hatalar bilinmiyordu, yan ürün | `e7f9c5001`, 7 Ağustos 2026; öncesi 2/2 çöküyor, sonrası 2/2 temiz |
| IPFW: geçersiz IPv6 önek uzunluğu (`::1/129`) → `errx` yolu, `ogs_thread_destroy` ABRT | 29 Kasım | aynı | aynı | `e7f9c5001`; 2/2 / 2/2 |
| IPFW: `fill_ip` `/32` önekte işaretli kaydırma (ub-shift) | 29 Kasım | aynı | aynı | iki adımda: `e7f9c5001` 24 desenden 16'sını kapattı (`ipfw2.c:2871`), kalan 8'i (`ipfw2.c:2890`, port aralıklı kural) `3c258a041` (16 Eylül 2026) kapattı; ikisinde de 2/2 / 2/2 |
| IPFW: boş akış tanımı → `ogs_ipfw_compile_rule` NULL işaretçi | 29 Kasım | aynı | aynı | `d13daddc0`, 23 Haziran 2026; 2/2 / 2/2 |

### C. Bilerek yeniden ürettiklerimiz (kör değil; yetenek kanıtı)
- **#4699 (028e1dbb5):** bağlanamayan IPv6 GTP-U eşli ikinci oturum → `ogs_fatal`. 27 Kasım'da canlı lab yakaladı; tetikleyiciyi commit
  iletisinden ben seçtim.
- **5GENT-Bench referans PoC'leri:** 21 hata, hepsi düzeltme öncesinde 2/2 çöküyor, sonrasında temiz.
- **Otomat öğrenmesi (29 Kasım):** P02 ve P10. Öğrenilen modelin çökme geçişlerinden bulundu, farklılık ölçütü 2/2. Alfabe bu hatalar
  bilinerek seçildi.
- **P17 (`metin-dilbilgisi`, 29 Kasım):** "permit" girdisi öncesi 2/2 çöküyor (`ogs-ipfw.c:73`), sonrası 2/2 temiz. Sınıf P17 bilindikten
  sonra yazıldı.

### D. Bilinen hataların kör sınavı (Bench)
- **Ajan v0 (yalnız dosya ipucu):** P01 (#4885), P12, P14 (#3207). Ezber sondası iz bulmadı.
- **Modelsiz temel tarama (bench'ten önce yazılmıştı, kör):** P12, P15.
- **Desen kataloğu 18/21:** kör değil, kataloğun sınıfları kıyas görüldükten sonra yazıldı.

## Özgünlük ve güncellik yeniden denetimi (2 Aralık 2026, upstream `65b40a328`)
- **Upstream kod (`2fb3ad246..65b40a328`, 44 commit):**
  - B1 `ogs_fqdn_parse`: düzeltilmedi; yerel yama uygulanıyor. Aynı dosyada **komşu işlev** `ogs_fqdn_build`, PR #5199 ile
    (soma0212, 26–29 Kasım) sınırlandı. Bu bizim bulgumuz değil, ama aynı bölgeye başkası da bakıyor.
  - B2 UDM/PCF/NSSF `sbi_xact`: üç dosya değişmedi, düzeltilmedi.
  - B3 Remote F-TEID: işlev `a2b9156eb` (30 Kasım, #5183) ile yeniden yazıldı; artık adres de eşleniyor, ama **IE uzunluğu hâlâ
    denetlenmiyor**. Yerel yama artık uygulanmıyor; bildirim yaması yeni koda göre yeniden yazılmalı.
  - B4 Framed-Route: `src/upf/context.c` değişmedi, düzeltilmedi; yama uygulanıyor.
  - B5 `ogs_sock_socket`: aynı satır duruyor, düzeltilmedi.
- **GitHub issue/PR (arama API'si, 25 Kasım sonrası güncellenen 116 issue ve 33 PR; ayrıca anahtar sözcük aramaları):**
  - Beş bulgunun hiçbiri için issue ya da PR bulunamadı.
  - Bağlam: 25 Kasım'dan beri birkaç kişi (ör. zhaofeidudu, SQ0409, gommj04) günde onlarca hata bildirimini herkese açık issue
    olarak açıyor; bakımcı birçoğunu 1–3 gün içinde düzeltiyor. Bölge kalabalık; gecikme özgünlük riskini büyütüyor.
- **Özel bildirim kanalı:** #5139'da (27 Kasım) bir başkası da "Report a vulnerability" formunun 404 verdiğini yazdı.
  - Bakımcının otomatik ön incelemesi API'nin `enabled: false` döndüğünü not etti.
  - Başlık Discussion #5150'ye çevrilip kilitlendi; bakımcı başka bir özel kanal (e-posta) bildirmedi. SECURITY.md hâlâ yalnız
    özel advisory'yi gösteriyor.
- **Yayımlanmış advisory:** ilk sayfadaki en yeni advisory 22 Ekim 2026. 29 Kasım'dan sonra yayımlanan yok. Özel/taslak advisory'ler
  dışarıdan görünmez; onlar için bilgi yok ("bulamadık", "yok" değil).

## 3 Aralık 2026 — bakımcı yanıtı ve issue paketi
- **Bakımcı yanıtı:** Sukchan Lee e-postaya "lütfen issue kullanın" diye yanıt verdi (Sudenur'un aktarımı). Kanal: herkese açık GitHub
  issue + PR.
- **B2 upstream'de düzeltildi:** `7fa3cb000` (3 Aralık, Sukchan Lee, "sbi: handle late responses after transaction owner removal",
  #5221). UDM, PCF ve NSSF artık alanları kaldırma ya da serbest bırakmadan önce okuyor.
  - #5221 başka birinin (SQ0409) AMF issue'su; düzeltmenin e-postamızla ilişkisi bilinmiyor.
- **Kalan dört bulgu (B1, B3, B4, B5):** issue + PR paketi `docs/guvenlik/bildirim/issue-2026-12/` altında hazır. Main `768177252`'ye
  karşı derlendi ve sınandı; ayrıntı aynı dizindeki README.
  - **B4 yaması genişletildi:** arama işlevlerindeki 2 ifade önceki yamada eksik kalmıştı; şimdi 6 ifade.
  - **B5'in yeni yeniden üretim yolu:** Open5GS'in kendi `tests/core/core socket-test` testi, IPv6'sız bir makinede yamasız sürümde
    heap-use-after-free veriyor. Tetikleyici girdi gerekmiyor.
  - **B1 koşulu düzeltildi:** "sıfır uzunluklu etiket" değil. Genel koşul: etiket girdide 1 bayt kalarak biter, son bayt uzunluk 1
    olarak okunur. 1–6 baytlık tüm girdilerde yamasız 4681 / yamalı 0 girdi dışı okuma.
- **Durum:** 4 issue AÇILDI (3 Aralık 2026). PR'lar henüz açılmadı (planlanan gün: 4 Aralık, Cuma).
  - B1 → #5233: https://github.com/open5gs/open5gs/issues/5233
  - B3 → #5234: https://github.com/open5gs/open5gs/issues/5234 (#5183'ten ayrı; GitHub "potential duplicate" gösterdi, #5183 okundu: adres eşleştirmesi, a2b9156eb ile düzeltilmiş)
  - B4 → #5235: https://github.com/open5gs/open5gs/issues/5235
  - B5 → #5236: https://github.com/open5gs/open5gs/issues/5236
  - PR gövdelerindeki `Fixes #…` satırları bu numaralarla dolduruldu.
  - **PR'lar açıldı (3 Aralık 2026, fork: sudenurozturkk/open5gs, dallar `fix-*`; taban `768177252`):**
    - B1 → PR #5237: https://github.com/open5gs/open5gs/pull/5237
    - B3 → PR #5238: https://github.com/open5gs/open5gs/pull/5238
    - B4 → PR #5239: https://github.com/open5gs/open5gs/pull/5239
    - B5 → PR #5240: https://github.com/open5gs/open5gs/pull/5240
  - Açmadan önce `open5gs/open5gs`'te aynı konuda açık/kapalı PR aranıp bulunamadı.
