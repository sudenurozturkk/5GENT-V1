# 5GENT — Teknik Rapor v1.0

**Açık kaynak 5G çekirdeklerinde kanıt kapılı, yayın öncesi güvenlik denetimi: yöntem, deneyler, bulgular**

| | |
|---|---|
| Sürüm | 1.0 — 2 Aralık 2026 |
| Hazırlayan | Sudenur (proje sahibi); geliştirme ve ölçümlerde yapay zekâ kodlama asistanı |
| Gizlilik | GİZLİ. 15 Ocak 2027'ye kadar paylaşılmaz. Çökme girdileri ve saldırı aracı içermez. |
| Hedef | Open5GS (C), ana dal; UPF (N4/PFCP, N3/GTP-U) ağırlıklı. Ek hedefler: lib/proto, lib/pfcp, SBI NF'leri, nghttp2, free5GC NAS (Go) |
| Ölçüm ortamı | Bulut kum havuzu (Linux x86-64, 2–4 çekirdek, KVM yok, çekirdek SCTP yok), clang ASan+UBSan. Telefon ya da gerçek operatör ağı ölçümü yok. |
| Bağlı belgeler | Bulgu sicili `docs/guvenlik/BULGULAR.md` · kayıt defteri `docs/KAYIT-DEFTERI.md` · tehdit modeli `docs/guvenlik/TEHDIT-MODELI.md` · günlükler `testlogs/` |

---

## 1. Yönetici özeti
1. **Bulgular:** Güncel Open5GS'te (2 Aralık 2026, `65b40a328`) **5 doğrulanmış, bildirilmemiş, düşük önemli** kusur var: 2 sınır dışı
   okuma, 2 serbest bırakma sonrası okuma, 1 tanımsız kaydırma. Bu kusurlar için uzaktan kod çalıştırma, bilgi sızıntısı ya da üretim
   derlemesinde hizmet dışı bırakma göstermedik. Bir altıncı aday (B6) bugünkü kodda yeniden doğrulanmadı; bildirilmeyecek.
2. **Bağımsız bulduklarımız:** Upstream'in sonradan düzelttiği hatalardan bazılarını aramadan, kanıt kapılarından geçirerek bulduk:
   - TLV havuzu tükenmesiyle uzaktan DoS (düzeltme `4a11dfd4f0`, Ocak 2026);
   - URR-ID aralık assert'i (sessiz düzeltme `21ef6bd35`);
   - Usage Report dizi taşması #4885 (canlı lab, kör deneme).
3. **5GENT-Bench (21 düzeltilmiş UPF/PFCP hatası, farklılık ölçütü):**

   | Yöntem | Sonuç | Model maliyeti |
   |---|---|---|
   | Modelsiz desen kataloğu | 18/21 | yok |
   | Ajan v0 | 3/18 | 11,2 M token |
   | Ajan desen yazarı | 3/21 | 0,26 M token |

   - Katalog sonucu **kör değil**: sınıflar kıyas görüldükten sonra yazıldı.
4. **Ön kayıtlı kör sınav (7 hiç görülmemiş hata):**

   | Yöntem | Ön kayıtlı ölçütle |
   |---|---|
   | Katalog | 0/7 |
   | Ajan | 0/7 |

   - Tahminimiz "en çok 1–2" idi; tutmadı.
   - Ajan bir hatada (K06) teyitli bir farklılık üretti, ama çökme düzeltme dosyasında olmadığı için ölçüt gereği sayılmadı.
   - **Sonuç:** sistem bilinen hata sınıflarında güçlü; görülmemiş hatalara genelleme henüz gösterilmedi.
5. **Öz denetim:** 5GENT'in kendisine yapılan saldırı testleri kritik bir tasarım açığı buldu: modelin ürettiği kod anahtar okuyabiliyor,
   ağa çıkabiliyordu. Açık kapatıldı (bubblewrap yalıtımı); takım 59/59.

## 2. Kapsam ve tehdit modeli
### 2.1 Arayüzler ve saldırgan konumu
| Arayüz | Protokol | Hedef NF | Saldırgan önkoşulu |
|---|---|---|---|
| N4 / Sxb | PFCP (UDP 8805) | UPF ← SMF | N4 ağında bir eş. Open5GS, eş kimliğini ayrıca doğrulamıyor (GHSA ve #4760'ta da kayıtlı). |
| N4 ters yön | PFCP Session Report | SMF ← UPF | Kötü niyetli ya da ele geçirilmiş UPF |
| N3 | GTP-U (UDP 2152) | UPF | gNB tarafı ya da N3 taşıma ağı |
| N1 / NAS | NAS-5GS / EPS | AMF / MME | UE (kimlik doğrulama öncesi kısmen) |
| SBI | HTTP/2 + JSON | UDM, PCF, NSSF… | SBA içinden bir NF; zaman aşımı yolu için yanıt vermeyen eş yeterli |

### 2.2 Kapsam dışı
- Canlı operatör ağı ya da üçüncü taraf sistem: hiçbir deney yalnız `127.0.0.x` dışına çıkmadı.
- RAN, SCTP/NGAP uçtan uca: ortamda çekirdek SCTP yok.
- Resmî MongoDB ile koşum. AMF labı abone verisi için MongoDB uyumlu FerretDB'yi (SQLite arka ucu) kullanır; kayıt ve PDU oturum kurma akışı bununla koşar.
- Silahlandırılmış exploit yazımı.

### 2.3 Kâhin
- **Kâhin:** ASan (bellek), UBSan (`-fno-sanitize-recover`, tanımsız davranış), süreç ölümü / `ogs_assert` / kilitlenme.
- **Sınırı:** mantık hatalarını görmez (yanlış eşleme, yanlış yanıt, yetki atlatma). Yazılan her "bulunamadı" bu kâhin içindir.

## 3. Sistem
### 3.1 Çalışma kipleri
| Kip | Ne yapar | Model |
|---|---|---|
| Geniş tarama (huni) | Envanter → model triajı → derin ajan | var |
| Kırmızı takım | Lider + 4 uzman (protokol, bellek, tamsayı, durum), çapraz itiraz | var |
| Varyant analizi | Güvenlik düzeltmelerinden desen → güncel koddaki kardeşler | kısmen |
| Canlı lab | ASan UPF'e durumlu PFCP/GTP-U dizileri, assert haritası | isteğe bağlı |
| Desen kataloğu | iFinder sınıflarının hedef sürümün IE ağacına uygulanması (8 sınıf, ~620 dizi) | yok |
| Otomat öğrenmesi | AALpy L# ile Mealy modeli; durum × desen; kalıntı risk | yok |
| Ajan desen yazarı | Model kaynağı okur, yalnız bildirimsel JSON mutasyon önerir | var (kod üretmez) |

### 3.2 Kanıt kapıları (deterministik, modelden bağımsız)
| Kapı | Denetlenen |
|---|---|
| T | Model "bulamadım" dese de araç kaydında hedefte çökme var mı |
| K1/K1c | Orkestratör çökmeyi yeniden üretiyor mu (canlı: taze süreçte 2/2) |
| K1b | Düzeltme sonrası sürümde aynı girdi çökmüyor mu (farklılık) |
| K2/K2c | Suçlu çerçeve hedef kodda mı; assert ise yığında ağ girişi var mı |
| D1 | Denetçinin etki iddiası ASan'ın erişim türüyle tutarlı mı |
| D2 | Denetçinin alıntıları kaynakta birebir var mı |
| Y1/Y2 | Yamasız çöker, yamalı çökmez mi; yamalı sürüm kısa fuzz'da temiz mi |

- **Denetçi:** kanıtçının akıl yürütmesini görmez; 3 oy kullanır.
- **Kural:** kapıdan geçmeyen hiçbir iddia "bulgu" sayılmaz.

### 3.3 Güvenlik tasarımı (öz denetim sonrası)
- **Yalıtım:** modelin ürettiği her şey bubblewrap içinde çalışır (`fivegent/guvenlik/yalitim.py`):
  - ağ yok, kök salt okunur;
  - `/root`, `/home` ve `/tmp` boş;
  - pid/ipc/uts ad alanları ayrı.
- **Ajan desen yazarı:** model kodu hiç çalışmaz; yalnız beyaz listedeki JSON alanları, 5GENT'in kendi kodlayıcısıyla kodlanır.
- **Bildirilmemiş bulgular modele gönderilmez:** istemlerden ve geri bildirimden süzülür (`BILDIRILMEMIS`).
- **Model anahtarı:** yalnız ortam değişkeninde; her commit öncesi depo taranır.

## 4. Yöntem ve deney düzeni
- **Anlık görüntü:** her hata için düzeltme öncesi ve sonrası sürüm `git archive` ile alınır; `.git`, ChangeLog ve testler silinir. Ajan
  geleceği göremez.
- **Farklılık ölçütü (Bench ve kör sınav):**
  - düzeltme öncesi 2/2 çöker;
  - sonrası 2/2 temiz;
  - çökme düzeltmenin dokunduğu `.c` dosyasında.
  - Ardından **teyit geçişi** (sonrası 2 ek tekrar, öncesi 1).
- **Referans PoC:** kümedeki 21 hatanın her biri için elle kuruldu ve 21/21 doğrulandı; ölçütün yanlış negatif vermediğini gösterir.
  Diziler depo dışında.
- **Ezber sondası:** model, hatayı commit iletisi ya da işlev adıyla "hatırlıyor mu" diye ayrı çağrılarla sorgulandı.
  - Bench-v0: 18/18'de iz yok.
  - glm ve qwen, P06/P08 için: iz yok.
  - Sonda ezberi dışlamaz.
- **Ön kayıt:** kör sınavın kümesi, ölçütü ve tahmini koşumdan önce commit'lendi. Koşum sırasında yapılan araç değişikliği aynı belgede
  açıklandı.
- **Tekrar:** çoğu ajan sonucu tek tekrardır. k=3 hedeflendi; model erişimi bitince yapılamadı. Sınır olarak yazıldı.

## 5. Sonuçlar
### 5.1 5GENT-Bench (PFCP/UPF; v0: 18 hata, v0.1: +3 = 21)
| Yöntem | Bulunan | Kör mü | Maliyet | Kaynak |
|---|---|---|---|---|
| Modelsiz temel mutasyon taraması | 2/18 (P12, P15) | evet | 0 | `testlogs/kiyas-v01-2026-11-29.md` |
| Ajan v0 (yalnız dosya adı ipucu) | 3/18 (P01, P12, P14) | evet (ezber sondası temiz) | 11,2 M token | `testlogs/kiyas-v0-pfcp-2026-11-28.md` |
| Ajan v0.1–v0.3, hibrit (zor alt kümeler) | 0–1 | — | 1,2–5,9 M | aynı |
| Desen kataloğu v0.1.1 | 18/21 | **hayır** (sonradan yazıldı) | 0 | aynı |
| Otomat öğrenmesi | P02, P10 | hayır (alfabe bilerek seçildi) | 0 | `testlogs/otomat-ogrenme-2026-11-29.md` |
| Ajan desen yazarı, tur 1 | 3/21 (P08, P12, P14) | ipucusuz; ezber sondası temiz | 0,26 M | `testlogs/ajan-desen-yazari-2026-11-29.md` |

### 5.2 Kör sınav v1 (ön kayıtlı; 12 hata, 7'si hiç görülmemiş)
| Alt küme | Katalog (607–622 desen/hata) | Ajan desen yazarı (33–58 desen/hata) |
|---|---|---|
| Hiç görülmemiş K01–K07 | **0/7** | **0/7** (+ K06'da ölçüt dışı teyitli farklılık) |
| Önceden görülen K08–K12 | 1/5 (K11, teyitli) | 0/5 |

- **K05:** katalog düzeltilen `errx` yoluna ulaştı, ama düzeltme sonrası aynı girdi sonraki bir IPFW hatasında çöktüğü için ölçüt
  sağlanmadı.
- **Ayrıntı:** `testlogs/kor-sinav-v1-sonuc-2026-11-30.md`.

### 5.3 Kapsam (llvm-cov; güncel UPF; `lib/pfcp`, `src/upf`, `lib/ipfw` bölgeleri)
| Kol | Kapsanan bölge | Yalnız bu kolun ulaştığı |
|---|---|---|
| Katalog (622 desen) | 3159 | 559 |
| Ajan tur 1 / tur 2 | 2605 / 2554 | 4 / 4 |

### 5.4 Kalıntı risk (güncel UPF, otomat × katalog)
- 2120 deneme, 0 çökme. Bu soyutlamada deneme başına %95 üst sınır ≈ %0,14 (üçler kuralı).
- Bu "hata yok" demek değildir; yalnız bu alfabe ve desen uzayı için geçerlidir.

### 5.5 Sonuçların yorumu
- **Güçlü yan:** deterministik kapılar ve farklılık ölçütü yanlış pozitifleri ayıkladı. Bir yanlış pozitif (hibrit P08) teyit geçişinde
  yakalandı ve geri çekildi.
- **Zayıf yan:** görülmemiş hatalarda bulma oranı ölçütle 0/7. Katalog Bench'e ayarlı; ajanın özgü kapsamı küçük (8 bölge).
- **Ürün konumu:** katalog geniş ve ucuz taban çizgisini verir; ajan değer anlamına (uzunluk, aralık, metin dilbilgisi) yönelir; kapılar
  ikisini aynı ölçütle doğrular. Durum bağımlı ve görülmemiş hatalarda sistem henüz kanıtlanmadı.

## 6. Bulgu sicili
### 6.1 Bildirilmemiş, güncel kodda duran bulgular
Hepsi 2 Aralık 2026'da `65b40a328`'e karşı yeniden denetlendi. CVSS puanı verilmedi: üretim derlemesinde güvenlik etkisi gösterilmedi;
puan tahmine dayanırdı. Önem, ölçülen etkiye göre bizim değerlendirmemizdir.

| ID | Bileşen / işlev | Sınıf (CWE) | Arayüz ve tetikleyen | Kök neden | Ölçülen etki | Önem | Nasıl bulundu | Durum |
|---|---|---|---|---|---|---|---|---|
| **B1** | `lib/proto/types.c` `ogs_fqdn_parse` | CWE-125 sınır dışı okuma; CWE-20 | NAS DNN/APN (UE), GTPv1/v2 APN, PFCP Network Instance / Node ID | Sıfır uzunluklu etiketten sonra girdi sınırı denetimi `j` ile `i` ayrışınca kayıyor | ASan: `heap-buffer-overflow READ 1`. 3,2 M girdilik benzetimde en çok 1 bayt dışarı. Canlı N4'te alım tamponu içinde; çökme yok. | Düşük | Ajan (glm), kırmızı takım (qwen), geniş tarama; yerel yama 19,8 M girdiyle farklılık testi | Bildirilmedi; yama hazır |
| **B2** | `src/{udm,pcf,nssf}` `*-sm.c` SBI zaman aşımı yolu | CWE-416 (havuz içi) | SBI'de yanıt vermeyen eş NF | `ogs_sbi_xact_remove()` sonrası `sbi_xact->assoc_stream_id` / `sbi_object_id` okunuyor | Zehirli havuzlu ASan'da UDM ve PCF canlı. Sürüm derlemesinde alanlar değişmiyor; tek iş parçacığı. | Bilgi / sağlamlaştırma | Varyant tarayıcı: bakımcının AUSF düzeltmesinin (`068881e88`) kardeşleri | **Upstream 3 Aralık'ta düzeltti** (`7fa3cb000`, #5221); bağımsız bulduk |
| **B3** | `lib/pfcp/context.c` `ogs_pfcp_far_find_by_pfcp_session_report` | CWE-130 uzunluk tutarsızlığı; CWE-125 | N4 ters yön: kötü niyetli UPF → SMF | Remote F-TEID IE uzunluğu okunmadan TEID/IPv4/IPv6 okunuyor | Harness'te ASan READ. Gerçek yolda alım tamponu içinde ≤ ~20 bayt; yalnız eşlemede kullanılıyor, geri gönderilmiyor. **SMF canlı denenmedi.** | Düşük | Elle, varyant analizi sırasında | Bildirilmedi; 30 Kasım'da işlev değişti (`a2b9156eb`), uzunluk denetimi hâlâ yok; yama yeniden yazılacak |
| **B4** | `src/upf/context.c` `add/remove_framed_route_to_trie` (6 ifade) | CWE-1335 hatalı bit kaydırma; CWE-758 | N4: tek IPv4 Framed-Route'lu oturum (SMF ya da N4 eşi) | `1 << bit`, `bit = 31`: işaretli `int` taşması | UBSan altında süreç durur (2/2, güncel HEAD). Sürüm derlemesinde (-O2) 2/2 temiz, süreç yanıt vermeye devam etti. | Düşük | Ajan v0, Bench koşumunda küme dışı; iki ayrı koşum | Bildirilmedi; yama hazır |
| **B5** | `lib/core/ogs-socket.c` `ogs_sock_socket` | CWE-416 | Yerel: `socket()` başarısız (ör. SCTP yok) | `ogs_sock_destroy(sock)` sonrası günlükte `sock->family` | 8 NF'de hata enjeksiyonuyla ASan `heap-use-after-free READ`. Uzaktan tetikleme yok. | Düşük | Hata enjeksiyonu (25 Kasım) | Bildirilmedi; yama hazır |
| B6 | `lib/core/ogs-timer.c` `ogs_timer_mgr_expire` (SMF) | CWE-416 (aday) | SMF zamanlayıcıları | Callback'in yineleme sırasında liste düğümünü silmesi | Yalnız zehirli havuzlu ASan'da görüldü | — | Zehirli havuz deneyi | **Bugünkü kodda yeniden doğrulanmadı**; bildirilmeyecek |

**Özgünlük (2 Aralık):**
- GitHub'da 25 Kasım sonrası güncellenen 116 issue ve 33 PR tarandı; anahtar sözcük aramaları da yapıldı. Yayımlanmış advisory'lerin
  ilk sayfası okundu.
- Beşi için başka bir bildirim **bulamadık**. Özel ya da taslak advisory'ler görünmez; "yok" denemez.
- Yakın çalışmalar:
  - #5183: B3'ün işlevi, ama farklı bir kusur;
  - PR #5199: B1'in komşu işlevi `ogs_fqdn_build`;
  - GHSA-3mxx-vq7h-x8ff: F-TEID uzunluğu, ama başka kod yeri.

### 6.2 Upstream'de düzeltilmiş, bizim bağımsız bulduklarımız
| Bulgu | Sınıf | Yöntem | Kör mü | Upstream düzeltme |
|---|---|---|---|---|
| TLV havuzu tükenmesi → `ogs_tlv_get` assert (uzaktan DoS, N4) | CWE-400 / CWE-617 | Durumcu ajan (başka hata ararken) | Evet | `4a11dfd4f0`, 11 Ocak 2026 |
| 1 baytlık URR-ID ile aralık assert'i | CWE-617 / CWE-20 | Ajan → `kisa-deger` desen taraması | Evet | `21ef6bd35`, 9 Haziran 2026 (sessiz) |
| #4885: 9+ URR'li oturum silinince Usage Report dizi taşması | CWE-787 / UB | Canlı lab, kör deneme 2 | Evet (düzeltme 30 Ekim 2026; ezber riski notlu) | `5282c8d8f` |
| AUSF `sbi_xact` remove sonrası okuma | CWE-416 | Statik varyant tarayıcı | Evet, ama upstream bizden 2 gün önce düzeltti | `068881e88` |
| Kesik IPv6 iç paket, `decode_ipv6_header` | CWE-125 | Katalog (kullanıcı düzlemi) | Kısmen | `21ef6bd35` |
| IPFW: eksik akış tanımında NULL işaretçi; `/129` önek `errx` yolu; `fill_ip` kaydırma UB; boş tanım | CWE-476 / CWE-1335 / CWE-617 | Katalog `metin-dilbilgisi` | Kısmen (sınıf P17 bilindikten sonra yazıldı) | `e7f9c5001`, `3c258a041`, `d13daddc0` |

- **Yazım kuralı:** "bulduk" ile "yeniden ürettik" ayrı yazılır. AUSF için "bakımcıdan önce" denmez.

## 7. Geçerlilik tehditleri ve sınırlar
- **İç geçerlilik:**
  - Ajan sonuçlarının çoğu tek tekrar; model servisi aşırı yüklüyken (503/429) yedek modele düşüldü, yanıtlayan model kaydedildi.
  - Kör sınavın ortasında araç değişti (geç ölüm atfı); açıklandı.
  - Ortam yeniden başladığı için yarım kalan kollar aynı derleme ve dondurulmuş desenlerle tamamlandı.
- **Kurgu geçerliliği:**
  - Farklılık ölçütü ve dosya eşleşmesi tutucu. K06 gibi düzeltmenin önlediği ama başka dosyada patlayan çökmeleri saymıyor.
  - Toplu düzeltmeler (P05) ve birleştirme commit'leri (P21) başka hataları sayabiliyor; elle hedef dışı işaretlendi.
- **Dış geçerlilik:**
  - Tek proje (Open5GS) ve çoğunlukla tek NF (UPF).
  - free5GC, eUPF ve ticari çekirdeklere genelleme ölçülmedi.
  - Ticari bir operatör çekirdeğinin tedarikçisi ve sürümü bilinmiyor; sonuçlar ona aktarılmaz.
- **Ezber:** açık ağırlıklı modellerin eğitim kesim tarihi bilinmiyor; ezber sondası yalnız açık hatırlamayı yakalar.
- **Kâhin:** yalnız bellek, tanımsız davranış ve süreç ölümü. Mantık ve yetki hataları ölçülmedi.

## 8. Sorumlu ifşa
- **Kanal durumu:** SECURITY.md özel advisory istiyor; form 404 veriyor (#5139; Discussion #5150'ye çevrilip kilitlendi).
- **Plan:**
  1. Bakımcıya e-posta (taslak: `docs/guvenlik/bildirim/EPOSTA-2026-12-02.md`).
  2. 4 Aralık'ta herkese açık issue + PR: B1 / B3 / B4 ayrı, B2 + B5 birlikte. B6 bildirilmez.
- **İlkeler:**
  - Tetikleyici girdi ve saldırı aracı paylaşılmaz.
  - 5GENT deposu ve adı bildirimde yer almaz.
  - Gönderim proje sahibinin kararı ve eylemidir.
- **Bildirilecek önem:** düşük önemli sağlamlık ve bellek güvenliği düzeltmeleri; "kritik zafiyet" denmez.

## 9. Mühendislik süreci
- **Kronoloji (ayrıntı `docs/KAYIT-DEFTERI.md` §2):**
  - 14–15 Kas: fizibilite;
  - 26 Kas: EVREN ile ajan, kırmızı takım, geniş tarama;
  - 27 Kas: varyant, canlı lab, öz denetim;
  - 28 Kas: Bench-v0;
  - 28–29 Kas: v0.1 (kapsam, katalog, GTP-U, hibrit);
  - 29 Kas: otomat öğrenmesi;
  - 29–30 Kas: ajan desen yazarı;
  - 29 Kas–2 Ara: kör sınav.
- **Kendi hatalarımız:** 24 kayıt, her biri belirti, etki, çözüm ve kaynakla `docs/KAYIT-DEFTERI.md` §4'te. En önemlileri:
  - modelin ürettiği kodun anahtara ve ağa erişebilmesi (kritik; yalıtımla kapandı);
  - eşzamanlı yeniden puanlamada adres çakışması (yanlış pozitif; geri çekildi);
  - geç ölüm atfı (yanlış atıf; düzeltildi ve açıklandı);
  - dosya eşleşmesiyle şişen sonuç (P21; elle düzeltildi).

## 10. Testler ve yeniden üretilebilirlik
| Takım | Kapsam | Sonuç |
|---|---|---|
| `fivegent/lab/test_lab.py` | PFCP/GTP-U kodlayıcı, desenler, kapsam, oylama, canlı kapılar, gerçek UPF, otomat, geç ölüm atfı | 96/96 |
| `fivegent/guvenlik/test_oz_denetim.py` | Yalıtım, anahtar maskeleme, istem enjeksiyonu, desen yazarı (S14: 10 kötü niyetli öneri reddi) | 59/59 |
| `fivegent/arayuz/test_sunucu.py` | Web arayüzü | 28/28 |
| `fivegent/ajan/testler/test_*.py` | ajan 22, ekip 24, geliştirmeler 23, tarama 14, varyant 9, go 13, kanıt ortamı 20 | hepsi geçti |

**Yeniden üretim:**

```
python3 fivegent/kiyas/taban.py --kume fivegent/kiyas/kume_kor_v1.json --desen --desen-siniflar tum --cikti <dizin>
python3 fivegent/kiyas/yeniden_puanla.py <dizin> --teyit
python3 fivegent/kiyas/tablo.py
```

- **Ham sonuç özetleri (girdisiz):** `testlogs/ham-2026-11-29_12-02/`, `fivegent/kiyas/sonuclar.json`, `fivegent/kiyas/sonuc_v0_L1.json`.

## 11. Sonraki çalışma
1. **İfşa:** bakımcı issue istedi (3 Aralık). B1, B3, B4, B5 için issue + PR paketi hazır ve sınandı (`docs/guvenlik/bildirim/issue-2026-12/`). Sonuçlar sicile işlenir.
2. **Kör sınav v2:** daha büyük küme (≥40), k=3 tekrar, dosya eşleşmesi yanında "düzeltmenin önlediği çökme" ölçütü. Bu ölçüt ön kayıtla
   tanımlanır, sonradan değil.
3. **Durum hataları:** otomat modeli ve ajan için dizi şablonları ("aynı eşle ikinci oturum", restorasyon).
4. **Genelleme:** free5GC ve eUPF UPF ile farklılık testi; VM tabanlı lab (SCTP, MongoDB) ile AMF/SMF.
5. **6G'ye uzanan yüzey:** O-RAN near-RT RIC / E2 (FlexRIC, OSC). ORANClaw'ın düzeltilmiş hatalarıyla kör kıyas.

## Ek A — Terimler
- **Farklılık (differential):** aynı girdinin düzeltme öncesi sürümü çökertip sonrasını çökertmemesi.
- **Kör:** yöntemin o hatayı ya da düzeltmesini önceden bilmemesi.
- **Teyit geçişi:** farklılığın ek tekrarlarla yeniden doğrulanması.
- **Kalıntı risk:** gözlenen 0 çökmeden, deneme başına çökme olasılığına %95 üst sınır.
- **IE:** PFCP Information Element.
- **NF:** Network Function.
- **UB:** tanımsız davranış.
