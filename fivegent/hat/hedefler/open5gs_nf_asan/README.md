# Open5GS tam NF suite — ASan derleme fizibilitesi (hat [1] Hedef Hazırlayıcı)

Bu klasör, 5GENT hattının **[1] Hedef Hazırlayıcı** bileşeni için en büyük açık
işi kapatır: *"Open5GS'i ASan ile (meson/ninja) baştan sona derle."* Önceki turlar
yalnız **ayrıştırıcı-düzeyi izolasyonla** (vendored `multipart_parser.c` +
asgari shim) gerçek koda ulaşmıştı; bu tur **tam NF suite'i** ASan altında derledi.

## Ne kanıtlandı (15 Kasım 2026, izole sandbox, 2 çekirdek)

- Araç zinciri bu sandbox'ta standart depolardan tamamlanıyor: `clang 18.1.3`
  vardı; `meson 1.12.1` (pip) ve `libclang-rt-18-dev` (apt) kuruldu. Open5GS
  derleme bağımlılıklarının tümü (`gnutls, libgcrypt, libssl, libcurl,
  libmicrohttpd, libnghttp2, libmongoc, libbson, yaml, talloc, c-ares, libtins`)
  apt'ten geldi; `usrsctp`/`freeDiameter`/`prometheus-client-c`/`libtins` meson
  subproject olarak çözüldü.
- `meson setup -Db_sanitize=address -Db_lundef=false -Dbuildtype=debugoptimized`:
  **rc=0, 11 s**, 4721 derleme hedefi. (`b_lundef=false` clang+ASan için gerekli.)
- **12 adet 5G NF ikilisi** ASan altında üretildi ve instrumented olduğu doğrulandı
  (`open5gs-amfd` içinde `__asan_init` sembolü; 7.6 MB):
  `amf smf upf nrf ausf udm udr pcf bsf nssf scp sepp`.
- Toplam derleme: **~404 s (~6,4 dk)**, 2 çekirdek. Log:
  `testlogs/open5gs-nf-asan-derleme-2026-11-15.log`.

## Bir gerçek engel ve çözümü (dürüst kayıt)

İlk `ninja` koşumu **freeDiameter** subproject'inde (4G Diameter yığını — MME/HSS/PCRF)
clang'ın `-Werror,-Wcompound-token-split-by-macro` hatasıyla durdu
(`GNUTLS_TRACE`/`CHECK_MALLOC_DO` makro genişlemesi `sctp3436.c:491`). Bu, **5G NF'lerini
etkilemeyen** bir 4G-EPC derleme katılığıdır. Çözüm: `-Dc_args` ile o uyarıyı
bastırmak (`-Wno-compound-token-split-by-macro -Wno-error=...`). Alternatif: gcc+ASan
(bu uyarı gcc'de yok). "bulamadık ≠ yok": engel gerçekti, kaynağı ve çözümü kayıtlı.

## Nasıl yeniden üretilir

```bash
./derle.sh /istediğiniz/çalışma/dizini
```

Script yalnız **derler**; hiçbir NF'yi çalıştırmaz.

## Hâlâ açık (sonraki gözetimli adımlar)

- **Canlı NF çalıştırma:** MongoDB + NF yapılandırması + ağ ad-alanı (netns) gerektirir;
  bu turda yapılmadı. Derleme fizibilitesi ≠ çalışma fizibilitesi.
- **UERANSIM** (sahte gNB/UE) kurulumu — NGAP/NAS tohumları için.
- Derlenen gerçek `open5gs-amfd`/`open5gs-smfd`/`open5gs-upfd` üstünde ASan ile
  canlı protokol fuzzing (hat [3]); şimdilik ayrıştırıcı-düzeyi harness'ler
  (`open5gs_gercek/`) gerçek kodu izole olarak kapsıyor.
- `CVE-2026-116543` advisory'si indirilemedi (PROVENANCE engeli); gerçek hata
  sınıfı teyitsiz. Sürüm haritası notu: `fivegent/CVE-2026-116543-KAYNAK-ANALIZ.md`.

## Kurallara uyum
Yalnız açık kaynak hedef (Open5GS, AGPL), izole bulut sandbox, gerçek operatör
ağına dokunulmadı, sorumlu ifşa çerçevesi, depo gizli. Yasak terim kullanılmadı.
