# 5GENT — Open5GS'in gerçek in-tree fuzzing hedefleri (ASan protokol fuzzing)

**Tarih:** 15 Kasım 2026 (gece turu 4)
**Ortam:** izole bulut sandbox, 2 çekirdek, clang 18.1.3, Ubuntu 24.04. Open5GS HEAD `117fd26b` (2.8.0, güncel/yamalı).
**Kapsam kuralı:** yalnız açık kaynak hedef, izole sandbox, gerçek operatör ağına dokunma yok, sorumlu ifşa, depo gizli (proje kuralları).

Bu klasör, önceki turların **en büyük açık işini** kapatır: *"derlenen gerçek Open5GS NF'leri üstünde ASan ile protokol fuzzing"* (gece turu 3 yalnız **derlemişti**, çalıştırmamıştı). Bu turda gerçek 5G çekirdek protokol ayrıştırıcıları **ASan + libFuzzer altında gerçekten koşturuldu**.

---

## ÖNEMLİ BULGU (kapsam/özgünlük) — "bulamadık ≠ yok"

Open5GS deposu, 5G çekirdek protokol ayrıştırıcıları için **bakımlı libFuzzer koşum takımlarını (harness) ZATEN içeriyor**: `tests/fuzzing/` altında `pfcp-message-fuzz.c`, `nas-5gs-message-fuzz.c`, `gtp-message-fuzz.c`, `ngap-message-fuzz.c`, `s1ap-message-fuzz.c`, `sbi-request-fuzz.c` ve diğerleri; ayrıca `.github/workflows/cifuzz.yml` ile **OSS-Fuzz/CIFuzz** entegrasyonu (koşum takımlarının bir kısmı AdaLogics imzalı, 2026). Yani **"Open5GS ayrıştırıcılarına harness yazmak" büyük ölçüde zaten yapılmış durumda.**

Bunun 5GENT için anlamı (dürüst konumlama, literatür §5 ile tutarlı):
- 5GENT'ın özgün katkısı **harness yazmak değil** (zaten yapılmış) — **agentik orkestrasyon + yanlış-alarm ayıklama + sorumlu raporlama** hattıdır.
- [2] Harness-üreten ajanın pratik değeri, **OSS-Fuzz kapsamının DIŞINDA** kalan yerlerdir: (a) OSS-Fuzz'da olmayan NF'ler / çekirdekler / ayrıştırıcılar (ör. daha az bilinen açık kaynak çekirdekler, operatöre özel yamalar), (b) mevcut stateless harness'lerin ulaşamadığı **durumlu (stateful)** derin yollar (kayıt→kimlik doğrulama→oturum; literatür §2.2), (c) harness üretim+triaj sürecinin bir **operatör ön-denetim kapısına** ürünleşmesi.
- Başvuru metnine girecek dürüst cümle: Open5GS çekirdeğinin kendi harness'leri olduğu; 5GENT'ın bunları **koşturup triaj eden ve kapsam dışını otomatik harness'leyen** bir orkestrasyon katmanı olduğu. "İlk", "tek" gibi iddia yok.

Bu, planın örtük varsayımını ("5GENT Open5GS'e harness yazar") düzelten bir kapsam bulgusudur ve `docs/arastirma/literatur-2026-11-15.md` §4 ile `docs/plan/PROJE-PLANI.md`'ye işlendi.

---

## Ne yapıldı (ölçülen, bu ortam/tarih)

Open5GS, meson fuzzing seçeneğiyle (`-Dfuzzing=true`) libFuzzer + ASan altında derlendi; üç gerçek 5G çekirdek protokol ayrıştırıcısı seed corpus'larıyla koşturuldu:

| Hedef | Çağrılan gerçek fonksiyon | Arayüz | Mönşet koşum | exec/s | cov | Çökme |
|---|---|---|---|---|---|---|
| `pfcp_message_fuzz` | `ogs_pfcp_parse_msg` + IE alt-ayrıştırıcıları | SMF↔UPF (N4) | 585.148 koşum / 91 s | ~6.430 | 336→ | yok |
| `nas_5gs_message_fuzz` | `ogs_nas_5gs_decode` | UE↔AMF (el yazımı bit kodek) | 2.060.807 / 61 s | ~33.783 | 1203 | yok |
| `gtp_message_fuzz` | `ogs_gtp2_parse_msg` | tünelleme | 1.157.546 / 61 s | ~18.976 | 612 | yok |

- **Derleme:** 3 hedef temiz derleme **14 s** (2 çekirdek). Araç zinciri standart depolardan tamamlandı (apt: `libclang-rt-18-dev`, `libtalloc-dev`, `libsctp-dev`, `libgnutls28-dev`, `libgcrypt-dev`, `libnghttp2-dev`, `libmicrohttpd-dev`, `libcurl4-gnutls-dev`, `libmongoc-dev`, `libtins-dev`, `flex`, `bison`; pip: `meson`).
- **Sonuç:** güncel **yamalı** 2.8.0'da bu bütçelerde **çökme görülmedi**. Bu, "ayrıştırıcıda açık yoktur" DEĞİLDİR — bütçe ve sürüm sınırlıdır ("bulamadık ≠ yok"). Mönşet koşum log'u: `testlogs/open5gs-fuzz-2026-11-15.log`.
- Instrumentasyon doğrulandı: üç ikili de `__asan_init` + SanitizerCoverage (`__sanitizer_cov_*`) içeriyor.

## Hat entegrasyonu ([3]→[4]→[5])

`kos_ve_siniflandir.sh` bir fuzzer'ı koşturur ([3]), çıktıdaki ASan izini `siniflandir_dogrula.py` üzerinden 5GENT [4] sınıflandırıcı + [5] doğrulayıcıya verir:
- **Temiz çıktı** → `[4]` "ASan imzası yok → temiz", `[5]` "cokme-yok". ("bulamadık ≠ yok" notuyla.)
- **Çökme** → `[4]` yapılandırılmış bulgu (sınıf, READ/WRITE, suçlu çerçeve, konum, stack-hash dedup, triaj sezgisi); `[5]` suçlu çerçeve gerçek ayrıştırıcıda mı harness'te mi diye gerçek-aday/yanlış-alarm etiketi.

Gerçek çökme yolu, yamasız hedefte doğrulandı (bkz. `../open5gs_gercek/`, #1247 `part[8]` sınıfı): `[4]` çıktısı `stack-buffer-overflow, READ 8 bayt, dedup e7f6764bd27f, triaj-gerekli`.

## Dürüst sınırlar

- Yalnız **derleme + stateless fuzzing** fizibilitesi kanıtlandı. **Canlı NF** (MongoDB + yapılandırma + ağ ad-alanı) ve **UERANSIM** ile uçtan uca stateful kampanya bu turda kurulmadı.
- Bu harness'ler **Open5GS'in kendisinin** (upstream) harness'leridir; 5GENT onları yazmadı — **koşturdu ve triaj hattına bağladı**. 5GENT'ın [2] ajanının otomatik harness üretimi, bu kapsamın DIŞI için anlamlı (yukarıdaki "ÖNEMLİ BULGU").
- Güncel yamalı sürümde çökme görülmemesi beklenen sonuçtur; garantili çökme demosu yamasız sınıf üstünde (`../open5gs_gercek/`).
- Üretilen ikililer/klon repoya konmadı (yalnız reçete + log + wrapper); derleme sandbox'ta yeniden üretilir.

## Yeniden üretim

```bash
./derle_fuzz.sh /tmp/open5gs_fuzz_build          # klon + deps + meson(fuzzing) + ninja(3 hedef)
./kos_ve_siniflandir.sh /tmp/open5gs_fuzz_build/open5gs/build_fuzz pfcp_message_fuzz 90
./kos_ve_siniflandir.sh /tmp/open5gs_fuzz_build/open5gs/build_fuzz nas_5gs_message_fuzz 60
./kos_ve_siniflandir.sh /tmp/open5gs_fuzz_build/open5gs/build_fuzz gtp_message_fuzz 60
```

Kurallara uyum: yalnız açık kaynak hedef, izole sandbox, gerçek operatör ağına dokunulmadı, sorumlu ifşa çerçevesi, depo gizli; yasak terimler kullanılmadı.
