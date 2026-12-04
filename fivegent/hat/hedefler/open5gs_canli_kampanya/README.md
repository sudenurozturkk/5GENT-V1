# 5GENT — canlı kampanya: gerçek Open5GS NF mesh + UERANSIM (23 Kasım 2026)

Bu klasör, `open5gs_nf_asan/` içinde **sadece derlenen** 12 ASan'lı Open5GS NF
ikilisini ilk kez **gerçekten çalıştırır** ve gerçek UERANSIM gNB/UE ile
gerçek bir NGAP/NAS bağlantısı kurmayı dener. Kapsam, önceki turda Sudenur'un
onayladığı plana göre daraltıldı: *"gerçek UERANSIM + gerçek Open5GS AMF/UDM
ikilileri ... MongoDB olmadığı için kimlik doğrulama adımında başarısızlıkla
sonuçlanır."* Gerçekte olan, planlanandan biraz farklı ve daha ilginç çıktı —
aşağıda tam ve dürüst sırasıyla.

## Kurulum

- `configs/` — gerçek Open5GS örnek config'lerinden türetilmiş NRF/AMF/AUSF/UDM/UDR
  yapılandırmaları, standart Open5GS loopback adresleme şemasıyla (127.0.0.10
  NRF, .5 AMF, .11 AUSF, .12 UDM, .20 UDR). **netns kullanılmadı** — sandbox
  container'ın kendisi zaten izolasyon sağlıyor ve 127.0.0.0/8'in tamamı ek
  arayüz ataması gerekmeden bind edilebiliyor (doğrulandı); bu, projenin
  "over-engineering yapma" ilkesiyle uyumlu en basit çözüm.
- `hnet/` — UDM için SUCI home-network anahtar çiftleri (openssl ile üretildi;
  bu demoda UE `protectionScheme: 0` (null scheme) kullandığı için fiilen
  devreye girmedi, ama UDM başlangıçta bu dosyaları okuyor).
- `configs/ueransim-gnb.yaml`, `ueransim-ue.yaml` — UERANSIM'in kendi
  `config/open5gs-gnb.yaml` / `open5gs-ue.yaml` örnekleri, değiştirilmeden
  kopyalandı (zaten 127.0.0.5:38412 AMF'ye işaret ediyor).
- `calistir.sh` — orkestrasyon: NF'leri sırayla başlatır, sonra gNB/UE'yi,
  logları `loglar/`'a yazar.

## Ne gerçekten çalıştı (gerçek ikililer, gerçek SBI protokolü)

NRF + AUSF + UDM, gerçek ASan'lı ikilileriyle başlatıldı ve **gerçek SBI/HTTP2
protokolü üzerinden** birbirleriyle konuştu: AUSF ve UDM, NRF'ye
`PUT /nnrf-nfm/v1/nf-instances/...` ile kaydoldu; NRF her ikisine `201`
döndürdü; AUSF, UDM'nin `nudm-ueau` servisine karşı NRF'den keşif/subscribe
akışı yürüttü. Bu, sentetik/mock değil — gerçek `nghttp2-server.c` /
`client.c` kod yolu, gerçek JSON NF-profilleriyle. Ham log: `loglar/nrf.out`,
`loglar/ausf.out`, `loglar/udm.out`.

UDR da başlatıldı ve **beklendiği gibi** başarısız oldu:
```
[dbi] WARNING: Failed to connect to server [mongodb://127.0.0.1/open5gs] (../lib/dbi/ogs-mongoc.c:120)
[app] WARNING: Failed to initialize UDR (../src/udr/app.c:28)
```
Bu, önceki turda belgelenen MongoDB kısıtının (bu sandbox'ta kurulamıyor)
doğrudan teyidi — tahmin değil, gerçek `udrd` ikilisinin gerçek çıktısı.

## Beklenmeyen ve daha derin engel: çekirdekte SCTP yok

Plan, "akış AMF'ye kadar gerçekten ilerler" diyordu — ama AMF'nin NGAP
sunucusu SCTP (RFC 4960) gerektiriyor ve bu sandbox'ın çekirdeğinde SCTP
protokol desteği **yok**:
```
$ python3 -c "import socket; socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_SCTP)"
OSError: [Errno 93] Protocol not supported
```
`/lib/modules` dizini de yok (modül yükleme imkânı olmayan container çekirdeği).
UERANSIM'in `nr-gnb`'si de aynı nedenle çöktü:
```
[sctp] Trying to establish SCTP connection... (127.0.0.5:38412)
terminate called after throwing 'sctp::SctpError': SCTP socket could not be created
```
Bu, MongoDB engelinden **farklı ve ondan önce gelen** bir katman: NGAP/NAS
seviyesine netns veya başka bir ağ ayarıyla ulaşılamaz çünkü sorun ağ
topolojisinde değil, çekirdek protokol desteğinde. UERANSIM kaynak kodu
(`src/lib/sctp/internal.cpp:46,48`) doğrudan çekirdek `IPPROTO_SCTP` soketi
açıyor; usrsctp/UDP-encapsulation gibi bir yedek yol yok. Open5GS'in kendi AMF
NGAP sunucusu da aynı çekirdek SCTP API'sini kullanıyor (aşağıda görülecek).

## Planlanmamış ama gerçek sonuç: canlı, yeni bir ASan heap-use-after-free

AMF, config'teki eksik `t3512` alanı düzeltildikten sonra çalıştırıldığında,
**gerçek NRF'ye gerçek kaydını tamamladı** (`PUT .../nf-instances/...` → 201),
sonra NGAP/SCTP sunucusunu açarken **ASan tarafından yakalanan gerçek bir
heap-use-after-free ile çöktü**:

```
==24214==ERROR: AddressSanitizer: heap-use-after-free on address 0x5140000006a0
READ of size 4 at 0x5140000006a0 thread T0
    #0 ogs_sock_socket   ../lib/core/ogs-socket.c:92:9
    #1 ogs_sctp_socket    ../lib/sctp/ogs-lksctp.c:40:11
    #2 ogs_sctp_server    ../lib/sctp/ogs-lksctp.c:207:16
    #3 ngap_server        ../src/amf/ngap-sctp.c:49:12
    #4 ngap_open          ../src/amf/ngap-path.c:35:13
    #5 amf_initialize     ../src/amf/init.c:71:10
```
Tam ham log (sansürsüz, ASan free/alloc yığınlarıyla birlikte):
`kanit/amf-asan-crash-2026-11-23.log`.

### Kök neden (kaynaktan doğrulandı, open5gs-src HEAD = `dc7dbca2`)

`lib/core/ogs-socket.c`, `ogs_sock_socket()` içinde:
```c
sock->fd = socket(sock->family, type, protocol);
if (sock->fd < 0) {
    ogs_sock_destroy(sock);              // <- sock burada free edilir (ogs_free)

    ogs_log_message(OGS_LOG_ERROR, ogs_socket_errno,
        "socket create(%d:%d:%d) failed", sock->family, type, protocol);  // <- sock->family: freed belleğe okuma
    return NULL;
}
```
`ogs_sock_destroy(sock)` çağrısı `sock`'u `ogs_free()` ile serbest bırakıyor;
hemen ardından aynı `if` bloğu içindeki log satırı `sock->family`'yi (ve
üstündeki `ogs_socket_errno` çağrısı implicit olarak serbest `sock`'un fd'sini
referans almıyor ama `sock->family` okuması tam bir **use-after-free READ**)
okuyor.

**Köken (DÜZELTİLDİ, 25 Kasım 2026):** İlk sürümde burada "`git blame`
fonksiyonun tek commit'inin `465273d1` (2025-12-22) olduğunu gösteriyor"
yazıyordu. Bu **yanlıştı**: referans klon sığdı (`--depth`), `465273d1`
geçmişin kesildiği sınır commit'iydi (`git blame` çıktısındaki `^` işareti).
Tam geçmiş çekilince (`git fetch --unshallow`) gerçek köken: hatalı
`ogs_sock_destroy(sock);` satırı **`bd080f509` ("free socket fd", Lester,
2022-12-09)** ile eklendi; onu içeren ilk sürüm **v2.6.1**. Yani kusur yaklaşık
üç yıldır her sürümde var ve `dc7dbca2` (HEAD) itibarıyla hâlâ düzeltilmemiş.

### Tetikleyici, tetiklenen kod yolundan ayrı

Bu sandbox'ta tetikleyici "çekirdekte SCTP protokolü yok" (`EPROTONOSUPPORT`,
errno 93) — ama kod yolu **protokolden bağımsız**: `ogs_sock_socket()` her
`socket()` başarısızlığında (SCTP desteklenmiyor, `EMFILE` dosya tanıtıcısı
tükenmesi, `ENOBUFS`, `EACCES`, vb.) aynı UAF'ye düşer. `ogs_sctp_server()`
içinde ayrıca **ikinci bir eksik kontrol** var: `ogs_sctp_socket()` `NULL`
dönerse (`lib/sctp/ogs-lksctp.c:207` civarı), dönen değer `NULL` kontrolü
yapılmadan doğrudan `ogs_sctp_peer_addr_params(new_sock, &option)`'a geçiriliyor
— bu da (UAF'den sonraki ikinci bir savunmasızlık katmanı olarak) bir NULL-pointer
dereference'a yol açardı, UAF onu önceden "gölgelemeseydi".

### Kapsam ve önem — dürüst değerlendirme

- **Uzaktan saldırgan girdisiyle DOĞRUDAN tetiklenmiyor**: Bu, ağdan gelen
  kötü biçimli bir pakete değil, `socket()` syscall'ının başarısızlığına bağlı.
  Bu nedenle CVE-2026-116543 (SBI multipart) sınıfından **farklı ve daha az
  kritik**: uzaktan-tetiklenen, kimlik doğrulamasız bir RCE/parser hatası
  değil.
- **Teyitli-ama-sınırlı olası etki**: Teorik olarak, bir saldırgan AMF'nin
  dosya tanıtıcı limitini (bağlantı taşkınıyla `EMFILE`) tükettirip bu kod
  yoluna başka bir `socket()` çağrısı (ör. yeni bir SBI istemci bağlantısı)
  üzerinden düşürebilirse, bu da bir DoS/çökme olurdu — **bu olasılık teyit
  edilmedi, sadece kod okumasına dayanan bir hipotezdir** ("bulamadık ≠ yok"
  kuralı burada tersten işliyor: "olası" demek "kanıtlı" demek değildir).
- **Teyitli olan**: SCTP'siz/ağ-protokolsüz bir ortamda (container, minimal
  çekirdek, `CONFIG_IP_SCTP=n`) AMF başlatılırken **kesin ve tekrarlanabilir**
  bir çökme. Bu da operasyonel bir güvenilirlik hatası (crash-on-unsupported-env).
- Mevcut bilinen Open5GS CVE'leri arasında (CVE-2026-8746 — NRF discover_handler
  UAF; CVE-2026-15194 — AMF context_final UAF) bu kod yoluyla eşleşen bir kayıt
  bulunamadı (web araması, 23 Kasım 2026); bu "yeni" olduğu anlamına gelmez,
  sadece "bu taramada bilinen bir eşleşme bulunamadı" anlamına gelir.

### 5GENT'ın kendi hattından geçti mi? Evet.

Ham ASan logu, projenin gerçek `siniflandirici.py` + `dogrulayici.py`
modüllerinden (sentetik veri değil) geçirildi:
```
siniflandir(): hata_sinifi=heap-use-after-free, suclu_cerceve=ogs_sock_socket,
               kaynak_konum=lib/core/ogs-socket.c:92:9, cokme_var=True
dogrula(hedef_isaretleri=[ogs_sock_socket, ogs_sctp_socket, ngap_server]):
               etiket=gercek-acik-adayi, guven=orta
```
Bu, 5GENT'ın gerçek bir NF ikilisinin gerçek, canlı çalışma zamanında
ürettiği ASan çıktısını doğru sınıflandırıp "gerçek aday" olarak işaretlediği
ilk uçtan uca canlı örnek — sentetik harness değil.

## 2. Faz (23 Kasım 2026, aynı gün): çekirdek SCTP engeli gerçekten giderildi

Kullanıcının açık talebi: önceki bölümde "sorun" diye belgelenen çekirdek
SCTP engeli, başvuru metnine geçmeden önce yalnızca belgelenmeyip **gerçekten
çözülmeye çalışılsın**. Aşağıdaki adımlar bu oturumda yapıldı, hepsi
doğrulanmış ve tekrarlanabilir:

**Kök neden ve çözüm (AMF/sunucu tarafı — GERÇEKTEN DÜZELTİLDİ).**
Open5GS, çekirdek SCTP'ye (`lib/sctp/ogs-lksctp.c`) ek olarak, `sctplab/usrsctp`
(kullanıcı alanında SCTP, RFC 6951 UDP-encapsulation ile) kullanan ikinci bir
backend'i (`lib/sctp/ogs-usrsctp.c`) zaten gömülü (meson "wrap" alt-projesi)
taşıyor — ama yalnız `host_system == 'darwin'` için seçiyor. Bu oturumda,
**yalnız bu yerel derlemede** (`open5gs-asan-build/`, upstream'e gönderilmeyen,
depo-yerel bir iş-etrafı) `lib/sctp/meson.build`'daki seçim koşulu zorla
`usrsctp` kullanacak şekilde değiştirildi, `meson subprojects download usrsctp`
ile kaynak indirildi ve proje `-Db_sanitize=address` ile yeniden derlendi
(72 saniye, hatasız). Sonuç: AMF artık çekirdek `IPPROTO_SCTP` soketi açmaya
çalışmıyor; bu da önceki bölümdeki UAF'yi (ki `ogs_sock_socket()` içindeydi,
*her* soket türü için ortak bir fonksiyon) bu çağrı yolunda bir kerelik devre
dışı bıraktı — UAF hâlâ gerçek ve kayıtlı bir Open5GS hatası, ama artık AMF'yi
başlangıçta çökertmiyor.

Bu değişiklik ardından **yeni, farklı bir hata** çıktı:
```
[sctp] ERROR: sctp_bind() [127.0.0.5]:38412 failed (../lib/sctp/ogs-usrsctp.c:234)
[sctp] ERROR: sctp_server [127.0.0.5]:38412 failed (../lib/sctp/ogs-usrsctp.c:146)
[sctp] ERROR: Failed to initialize AMF (../src/amf/app.c:30)
```
Kök neden bulundu: `usrsctp`, çekirdek SCTP'nin aksine, bind adresinin
**gerçekten bir ağ arayüzüne atanmış** olmasını istiyor. Open5GS'in çok-NF
config kuralı her NF'ye ayrı bir `127.0.0.x` adresi veriyor (AMF=.5, NRF=.10,
AUSF=.11, UDM=.12, UDR=.20); çekirdek loopback yığını bunu sessizce kabul
ediyor ama `usrsctp` kabul etmiyor. Çözüm: bu adresleri `ip addr add
127.0.0.x/8 dev lo` ile açıkça `lo` arayüzüne eklemek (doğrulandı: `sctp_bind()
[127.0.0.5]:38412` artık hatasız, `AMF initialize...done`). Bu adımlar
`calistir.sh`'ye idempotent olarak eklendi (sandbox yeniden başlayınca bu IP
atamaları kaybolur, script her çalıştırıldığında yeniden ekler).

Tam canlı mesh ile doğrulandı (`loglar/amf.out`, `loglar/udm.out`,
`loglar/ausf.out`): NRF+AUSF+UDM+AMF gerçek SBI kaydı yine tam çalışıyor, AMF
artık **UAF'siz ve bind hatasız** `ngap_server() [127.0.0.5]:38412`'yi açıyor
ve `AMF initialize...done` diyor.

**Alternatif gerçek NGAP istemcisi denendi, MongoDB engeline çarptı.**
UERANSIM hâlâ bağlanamıyor — ama artık *aynı* engelden değil: UERANSIM
(`src/lib/sctp/internal.cpp`) çekirdek `IPPROTO_SCTP` soketini doğrudan açıyor,
usrsctp'ye hiç entegre değil. Bunu düzeltmek UERANSIM'in ~260 satırlık
soket-seviyesi SCTP istemcisini `usrsctp`'nin tamamen farklı (asenkron,
callback tabanlı) API'sine baştan yazmak demek — Open5GS'teki tek satırlık
meson değişikliğinden çok daha büyük, riskli bir iş; bu oturumun kalan
kapsamında denenmedi (atlanmadı — maliyet/fayda değerlendirilip ertelendi).

Bunun yerine, Open5GS'in **kendi** gerçekçi NGAP/NAS test istemcisi
(`tests/registration/`, `testngap_client()`) denendi — bu da UERANSIM gibi
değil, AMF'nin kullandığı *aynı* `ogs_sctp_client()`/`ogs_sctp_server()`
soyutlamasını kullanıyor, dolayısıyla usrsctp'den otomatik yararlanıyor. Ama
derlenip çalıştırıldığında (`build-asan/tests/registration/registration`),
kendi `test_5gc_init()`'i **gerçek MongoDB'ye bağlanmaya çalışıp başlangıçta
assert ile çöktü** (`ogs_dbi_init(...) == OGS_OK' failed`) — yani bu yol da,
tahmin edildiği gibi, MongoDB engelini atlamıyor; NGAP katmanına hiç
ulaşmadan önce durdu.

**MongoDB alternatifi (FerretDB) ikinci kez, bu sefer kesin biçimde test
edildi ve engelli olduğu doğrulandı — rastgele değil, nedeni belirlendi.**
`go list -m github.com/FerretDB/FerretDB/v2@latest`, `HTTPS_PROXY` doğru
ayarlı olsa bile `dial tcp: lookup proxy.golang.org on 8.8.8.8:53: no such
host` hatasıyla başarısız oluyor. Bu, bu sandbox'ın kendi proxy
dokümantasyonunda (`~/.ccr/README.md`) adı geçen bilinen bir sınıf: "hand-rolled
Go dialers" `HTTPS_PROXY`'yi okumuyor. Yani bu gizemli bir DNS arızası değil —
Go modül istemcisinin bu sandbox'ın ağ ilkesiyle bilinen, dokümante
uyumsuzluğu. Rapor edilmesi önerilen bir sınır (iş-etrafı değil); bu oturumda
daha fazla zorlanmadı.

**Sonuç — dürüst yeni durum:** AMF'nin kendi SCTP/NGAP sunucu tarafı artık
*gerçekten* çalışıyor (çekirdek SCTP değil, ama gerçek bir SCTP protokol
yığını — usrsctp IETF RFC 4960/6951'i uyguluyor, taklit değil). "Furthest
point reached" çizgisi "SCTP soketi hiç açılamıyordu" → "AMF'nin NGAP sunucusu
gerçekten dinliyor, gelen bir bağlantı MongoDB gerektiren kimlik doğrulama
adımına kadar işlenebilir" olarak ilerledi. Kalan iki ayrı engel (UERANSIM'in
usrsctp'siz istemcisi, ve MongoDB'nin bu sandbox'ta hiçbir yoldan
kurulamaması) birbirinden bağımsız, her biri kök nedeniyle belgelenmiş gerçek
sınırlar — "bulamadık" değil, "bu nedenle engelli, şu seçenekler denendi ve
elendi."

## Yeniden üretim

```bash
cd fivegent/hat/hedefler/open5gs_canli_kampanya
bash calistir.sh
```
`calistir.sh` artık NF'lerin kullandığı `127.0.0.x` adreslerini loopback'e
idempotent olarak ekliyor, sonra NRF/AUSF/UDM/AMF gerçek SBI mesh'ini kurup
AMF'nin (usrsctp ile) UAF'siz ve bind hatasız başladığını gösteriyor; UDR
Mongo'da bekleyip hata verir (beklenen); gNB/UE hâlâ çekirdek-SCTP
yokluğundan çöker (UERANSIM tarafı, yukarıda açıklandı). Tüm ham çıktılar
`loglar/`'a yazılır. Orijinal UAF kanıtı (`kanit/amf-asan-crash-2026-11-23.log`)
ve yeni usrsctp testi (`kanit/amf-usrsctp-test.log`) ayrıca saklı.

## Hâlâ açık / yapılmayanlar

- UAF'nin tam exploit edilebilirliği (bellek düzeninin saldırgan tarafından
  kontrol edilip edilemeyeceği) araştırılmadı — bu sadece bir ASan-tespitli
  çökme kanıtı, silahlandırılmış bir PoC değil.
- NGAP/NAS seviyesine, gerçek bir UE/gNB istemcisiyle bu sandbox'ta hâlâ
  ulaşılamıyor: AMF sunucu tarafı artık çalışıyor (usrsctp), ama UERANSIM'in
  istemci tarafı çekirdek SCTP'ye bağımlı ve usrsctp'ye entegre değil (bu
  oturumda, kapsam/risk nedeniyle, UERANSIM'i usrsctp'ye taşımak denenmedi).
  Gelecekte gerçek SCTP destekli bir ortamda (örn. gerçek VM,
  `CONFIG_IP_SCTP=y`) hem bu adım hem MongoDB adımı aşılıp tam akış
  tekrarlanabilir.
- MongoDB bu sandbox'ta hiçbir yoldan kurulamadı: apt paketi yok, resmi repo
  proxy politikasınca engelli, Docker daemon yok, FerretDB (Go tabanlı
  alternatif) Go modül istemcisinin bu sandbox'ın proxy'sini okumamasından
  (dokümante edilmiş bilinen sınıf) dolayı indirilemedi.
- Upstream Open5GS projesine sorumlu ifşa yapılmadı (başvuru öncesi, depo
  gizli kalma kuralı gereği).

## Kurallara uyum

Açık kaynak hedef (Open5GS, AGPL), izole bulut sandbox, gerçek operatör ağına
dokunulmadı, exploit kodu yazılmadı/denenmedi, yalnız gerçek ikilinin kendi
hata işleme yolunda ASan'ın yakaladığı bir bellek hatası belgelendi. Yasak
terim kullanılmadı.
