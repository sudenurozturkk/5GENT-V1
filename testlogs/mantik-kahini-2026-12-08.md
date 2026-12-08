# Mantık-hatası kâhini — ilk sürüm ve canlı ölçüm (8 Aralık 2026)

Ortam: bulut Linux kum havuzu (4 çekirdek, Linux 6.18, root, Python 3.13, clang 18). Hedefler yalnız bu kum havuzunda,
127.0.0.x üzerinde başlattığımız süreçlerdi. Gerçek ağa dokunulmadı. Model çağrısı yapılmadı.

## Ne yapıldı

- `fivegent/kahin/` paketi yazıldı:
  - protokolden bağımsız olay modeli ve JSON satırı arayüzü;
  - altı genel denetleyici türüyle bildirimsel kural motoru;
  - 13 kural (7 NAS-5GS, 6 PFCP);
  - PFCP adaptörü;
  - K1m mantık kapısı (taze süreçte 2/2);
  - NGAP/NAS adaptör arayüzü (AMF labı ayrı dalda);
  - modelsiz canlı PFCP mantık taraması (`pfcp_canli.py`).
- Atıflar ETSI PDF'lerinden okunarak yazıldı: TS 33.512 V19.1.0, TS 33.501 V19.7.0, TS 24.501 V19.8.0, TS 29.244 V19.6.0.
  - 27 atıftan 23'ü `dogrulandi`.
  - 1'i `dogrulanmadi`: K-NAS-07'deki Service Request red varsayımı.
  - 3'ü `beklenti`: K-PFCP-01, -04 ve -05'in ana dayanağı. 3GPP metni başka eşin oturumuna erişimi açıkça yasaklamıyor.
    TS 29.244 §7.2.2.4.1 NOT'u, SEID'in kaynak IP'ye bağlı olmadığını söylüyor. Kural yine de güvenlik beklentisi olarak
    tutuldu ve bu durum raporda ayrıca yazılıyor.
- Lab dosyalarında küçük bağlantı noktaları yapıldı:
  - `lab/nf.py`: `"seid": "es:<adres>"` çözümü eklendi; gönderilen isteğin özeti adım kaydına (`istek`) yazılıyor.
  - `lab/canli_operasyon.py`: `--mantik` seçeneği eklendi. Ajan her denemede kâhin özetini görüyor. İhlalli diziler K1m
    kapısına giriyor. Defterde "Mantık kâhini" bölümü var.

## Ölçüm: canlı UPF, 11 sondaj dizisi (her biri taze süreçte; ihlal varsa +2 taze yeniden oynatma)

| Hedef | Derleme | Sonuç |
|---|---|---|
| Open5GS `57a8050` (8 Aralık 2026 HEAD) | ASan+UBSan (function/alignment kapalı, recover yok) | 11/11 dizide kural ihlali yok, çökme yok (24 sn) |
| Open5GS `9b2a3e3` = `941e4cc^` (Issue #4762 düzeltmesi öncesi) | aynı | 2 ihlal **taze süreçte 2/2**: K-PFCP-04 (`fseid-devralma`), K-PFCP-05 (`ue-ip-devralma`) (42 sn) |

Sondajlar:
- kontrol (yaşam döngüsü; aynı eşin F-SEID tekrarı);
- eşler arası değişiklik ve silme (dernekli ve derneksiz);
- derneksiz kurulum;
- silme sonrası erişim;
- CP F-SEID devralma;
- UE IP devralma;
- kurulmamış SEID'e erişim.

Güncel sürümdeki yanıtlar:
- eşler arası Modification/Deletion: Cause 65;
- F-SEID devralma: Cause 69;
- UE IP devralma: Cause 64;
- derneksiz kurulum: yanıtsız.

Düzeltme öncesi sürümde ikinci eş (127.0.0.49), birincinin CP F-SEID'ini taklit ederek kurulum yaptı. Kurulum Cause 1 ile
kabul edildi ve birincinin UP SEID'ini döndürdü. Birincinin sonraki Modification isteği Cause 65 aldı; yani asıl sahip
oturumunu kaybetti.

**Bu, kâhinin olumlu denetimidir; yeni bir bulgu değildir.** Hata upstream'de bilinir ve 3 Eylül 2026'da 941e4cc ile
düzeltilmiştir. Bu ölçüm, kâhinin gerçek bir mantık hatasını kapıyla yakalayabildiğini ve güncel sürümde yanlış alarm
vermediğini gösterir.

## Bulgular

- **Yeni zafiyet adayı yok.** Güncel Open5GS UPF'te 11 diziyle hiçbir PFCP kuralının ihlalini **bulamadık**. Bu, ihlal
  olmadığı anlamına gelmez. Diziler az sayıda ve elle seçilmiştir.
- Gözlem (bulgu değil, doğrulanmadı): güncel `n4-handler.c` temizleme yolunda, aynı eşin var olan CP F-SEID ile
  gönderdiği **reddedilen** ikinci Establishment, var olan oturumun kurallarını temizliyor (`ogs_pfcp_sess_clear`), oturumu
  ise bırakıyor. Yalnız aynı eşi etkiliyor. Kâhin kuralı yok; canlı denenmedi.
- Yanlış alarm, düzeltildi: ilk canlı koşumda kontrol dizileri K-PFCP-06 ihlali verdi. Neden, motorda isteğe bağlı
  `sifirla` filtresi yokken bağlamın her olayda sıfırlanmasıydı (`filtre_uyar(None)` "her şeye uyar" dönüyordu).
  Düzeltildi ve kontrol dizileri teste girdi.

## Testler

- `fivegent/kahin/test_kahin.py` 97 denetim içeriyor:
  - olay biçimi;
  - kural kümesi;
  - her NAS ve PFCP kuralı için olumlu ve olumsuz sentetik diziler;
  - kaydedilmiş 3 gerçek dizi ile PFCP adaptörü (eski kayıt biçimi için yeniden kodlama dahil);
  - K1m kapısı;
  - NAS JSON satırı arayüzü ve sahte AMF ile kapı;
  - canlı operasyon bağlantısı (sahte NF);
  - iki UPF sürümüne karşı canlı koşum.
  UPF ikilisi yoksa canlı kısım ATLANDI yazar. Temiz ortamda 87 geçti, 1 atlandı.
- `python3 scripts/testleri_kos.py`: derleme ağacı ve aalpy yokken 19 dosya, 0 başarısız. `ruff check .` temiz.
- Not (ortam): bu oturumda `/tmp/open5gs_fuzz_build` altına GÜNCEL Open5GS klonlandı. Bu ağaç varken
  `test_kanit_ortami.py` U4 KALIR, çünkü test, Remote F-TEID uzunluk denetimi olmayan eski bir ağacı varsayıyor. Güncel
  `lib/pfcp/context.c:2223` bu denetimi içeriyor. `main` üzerinde de aynı sonuç alındı; bu dalın değişikliğinden
  kaynaklanmıyor. `test_lab.py` ise aalpy kurulu değilse çöküyor (`make kur` ile kurulur; bu da dal dışı).

## Canlı koşulamayanlar ve açık işler

- K-PFCP-06'nın "reddedilen kurulumun bıraktığı bağlam" yolu deterministik bir diziyle sınanamadı. UP SEID'ler rastgele
  havuzdan geliyor; ölçülen değerler 170, 237, 13 ve 101. Güncel sürüm bu yolu e9679ff ile kapatmış (29 Kasım 2026).
- NAS kuralları yalnız sentetik dizilerle sınandı. AMF labı (`gelistirme/amf-ngap-lab`) birleşince `nas_ngap.py`
  sözleşmesiyle bağlanmalı. Adaptörün `sonuc` ve `guvenlik_baglami` çıkarımları belgelenmeli.
- K-NAS-05'te güvenli değişimden sonraki korumasız Deregistration Request (switch-off ayrımı) modellenmedi. K-NAS-07'de
  switch-off türü deregistration tetik değil.
- K-NAS-04 (NEA0): Open5GS varsayılan `amf.yaml.in` ciphering_order NEA0 ile başlıyor. Varsayılan yapılandırmada ihlal
  bir yapılandırma bulgusudur, kod hatası değildir.
- Durumcu ajanla `--mantik` canlı operasyonu (modelli) bu oturumda koşulmadı; yalnız sahte NF ile sınandı.
- SBI (yetkisiz NF çağrısı) kuralları henüz yok.

---

# Ek: ikinci tur (8 Aralık 2026 akşamı) — K-PFCP-07 ve SBI

Ortam aynı: bulut Linux kum havuzu, yalnız 127.0.0.x üzerinde kendi başlattığımız süreçler. Model çağrısı yapılmadı.
Kural sayısı 17'ye çıktı. Yeni kuralların atıflarına TS 29.510 V19.8.0 da eklendi (ETSI PDF'inden okundu).

## K-PFCP-07: reddedilen tekrar kurulum var olan oturumu değiştiriyor (Open5GS UPF 57a8050) — sorumlu ifşa bekliyor

- Dizi: dernek → oturum kurulumu (CP SEID 7) → Update PDR 1 (Cause 1) → aynı CP F-SEID ile PDI'sı eksik ikinci kurulum
  (Cause 66) → aynı Update PDR 1 (Cause **69**).
- Kâhin sonucu: K-PFCP-07, olay 4. Taze süreçte 2/2 yeniden üretildi. Kontrol dizisinde (aynı güncelleme iki kez, arada
  reddedilen istek yok) ihlal yok.
- Neden: `src/upf/n4-handler.c` temizleme yolu, oturum yeni oluşturulmadıysa (`created == false`)
  `ogs_pfcp_sess_clear` ile VAR OLAN oturumun kurallarını siliyor. Oturum ise kalıyor.
- 3GPP: TS 29.244 §6.3.2.3 (doğrulandı) başarısız kurulumda yalnız ALINAN kuralların atılmasını ve oturum bağlamı
  oluşturulmamasını söylüyor.
- Etki (değerlendirme, düşük): yalnız oturumun sahibi CP eşi tetikleyebiliyor; başka eş `pfcp-sm.c` düğüm denetimine
  takılıyor. Hatalı bir tekrar kurulum, oturumu ayakta bırakıp iletim kurallarını sessizce siler. Sonuç kullanıcı
  düzleminde kesintidir. Kullanıcı trafiği ölçülmedi.
- Yerel yama adayı: `fivegent/kahin/yamalar/open5gs-57a8050-k-pfcp-07.patch`. Restoration Indication taşımayan tekrar
  kurulum, kurallara dokunmadan Cause 64 ile reddediliyor.
  - Yamalı UPF'te 12 sondaj dizisinde ihlal yok, çökme yok.
  - Yan etki: ihlalsiz tekrar kurulum da artık Cause 64 alıyor. SMF yeniden başlatma kurtarma yolu (Restoration
    Indication) değişmedi ama canlı sınanmadı.
- Upstream'e bildirilmedi (ekip kararı).

## SBI: Open5GS NRF 57a8050, 7 sondaj dizisi, iki yapılandırma

| Yapılandırma | K-SBI-01 (keşif izin listesi) | K-SBI-02 (başkasının profili) |
|---|---|---|
| h2c (TLS yok) | ihlal yok; allowedNfTypes uygulanıyor | kural uygulanmaz (istemci kimliği yok). Gözlem: farklı kaynak adres başkasının profilini yazıp/güncelleyip silebiliyor (200/204). TLS'siz dağıtımda beklenir; bulgu sayılmadı. |
| mTLS (`verify_client: true`, geçici CA) | ihlal yok | **3 dizide ihlal, taze süreçte 2/2**: `nf-b` sertifikası, `nf-a`'nın kaydettiği profili üzerine yazdı (200), güncelledi (204), sildi (204) |

- mTLS'in gerçekten uygulandığı denetlendi: sertifikasız istemcinin bağlantısı kurulamıyor (curl 56).
- Neden: `lib/sbi` içinde istemci sertifikasından kimlik okuyan kod BULAMADIK. Sertifika yalnız CA'ya göre doğrulanıyor;
  NF Instance ID'ye bağlanmıyor.
- 3GPP: TS 33.501 §13.1.0 (doğrulandı) uç sertifikalardaki kimliklerin doğrulama ve politika denetimleri için
  kullanılacağını söylüyor. Kaydın sertifikadaki NF Instance ID'ye bağlanması gerektiği ise çıkarımdır (`beklenti`).
- Değerlendirme: mTLS'li bir dağıtımda geçerli SBA sertifikası olan herhangi bir NF, başka bir NF'in NRF kaydını
  (adresleri dahil) değiştirip silebiliyor. Bu, keşif yoluyla trafiğin yönlendirilmesine açık kapı bırakır. Saldırgan,
  operatör CA'sından sertifika almış bir NF olmalıdır.
- Durum: sorumlu ifşa bekliyor. Bilinen bir tasarım sınırı olup olmadığını upstream'de aramadık ("bulamadık" demiyoruz;
  aranmadı).
- Yerel yama adayı: `fivegent/kahin/yamalar/open5gs-57a8050-k-sbi-02.patch` (nghttp2 sunucusu SAN URI
  `urn:uuid:` değerini isteğe ekliyor; NRF, `verify_client` açıkken yoldaki nfInstanceId ile eşleşmeyen
  NFRegister/NFUpdate/NFDeregister'ı 403 ile reddediyor).
  - Yamalı NRF'te başkasının profiline yazma, güncelleme ve silme 403 alıyor; kendi profili üzerindeki işlemler kabul.
  - h2c davranışı değişmedi; çökme yok.
  - Yan etki: bir sertifika yalnız kendi NF Instance ID'sini kaydedebiliyor. Sertifikasında SAN URI olmayan NF'ler
    kaydedemez.
- K-SBI-03 (belirteçsiz istek): Open5GS kaynağında OAuth2 / erişim belirteci desteği BULAMADIK. Kural yalnız `oauth2_zorunlu`
  yapılandırmasında uygulanır ve yalnız sentetik dizilerle sınandı.

## Testler (ikinci tur)

- `test_kahin.py` 128 denetimin hepsini geçti. Buna K-PFCP-07, SBI kuralları, iki yeni gerçek kayıt (`ornekler/`) ve canlı
  NRF (h2c + mTLS) dahil.
- Kaydedilmiş PFCP örnekleri, `govde_ozeti` alanı için aynı dizilerle yeniden alındı (UP SEID değerleri bu yüzden ilk
  sürümdekinden farklı).

## Yapılmayan: modelli `canli_operasyon.py --mantik` koşumu

Bu oturumda koşulmadı. Özgün görev "model çağrısı gerekmez" diyordu; model kredisi harcamak için kullanıcının açık onayını
bekliyorum. Bağlantı yalnız sahte NF ile sınandı.

## Açık işler

- SMF yeniden başlatma kurtarma (Restoration Indication) yolunun K-PFCP-07 yamasıyla canlı sınanması.
- SBI üretici tarafı (SMF/AUSF'e yetkisiz NF türünden servis çağrısı; TS 33.501 §13.3.0 statik yetkilendirme): kural
  yazılmadı, canlı denenmedi.
- K-SBI-01'i yamalı mTLS'te ölçmek için sondajın üretici profilini kendi sertifikasıyla kaydetmesi gerekiyor.
