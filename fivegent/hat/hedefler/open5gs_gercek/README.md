# 5GENT — GERÇEK Open5GS SBI multipart ayrıştırıcısı: ASan + libFuzzer hedefi

**Tarih:** 15 Kasım 2026 gece turu · **Ortam:** izole bulut sandbox, clang 18.1.3, 2 çekirdek, libclang-rt-18-dev (libFuzzer+ASan runtime).

Bu dizin, 5GENT'ın "bilinen bir bellek açığı sınıfını açık kaynak 5G çekirdeğinde izole ortamda yeniden-bulma" stratejisinin **gerçek Open5GS kaynağı üzerinde** ilk çalışan örneğidir. Önceki turlarda hat yalnız **sentetik** bir hedefte (`../sbi_parca_hedef.c`) koşmuştu; burada hedef Open5GS'in **değiştirilmemiş** ayrıştırıcı kodudur.

> Kurallar: yalnız açık kaynak hedef; izole sandbox; gerçek operatör ağına dokunulmadı; sorumlu ifşa çerçevesi; depo gizli. "Yeni açık bulduk" iddiası **yoktur** — kaynakta zaten var olan, **yıllar önce yamalanmış** bir sınıf yeniden üretilir. Yasak terimler kullanılmadı.

---

## 1. Önemli düzeltme — sürüm haritası (bu turun ana bulgusu)

Önceki not (`fivegent/CVE-2026-116543-KAYNAK-ANALIZ.md`, 14 Kasım) `parse_multipart`'taki sabit `part[8]` taşmasını **CVE-2026-116543** ile eşleştirmişti. **Bu eşleştirme yanlıştır** ve kaynaktan düzeltilmiştir:

- `part[8]` taşmasını engelleyen guard (`num_of_part < OGS_SBI_MAX_NUM_OF_PART` + "Overflow num_of_part #1247") Open5GS'e commit **`d919b2744`** ("[AMF] fix the memory problem (#1247)", **2021-11-17**) ile eklendi; ilk içeren sürüm **v2.4.0**.
- Yani `part[8]` taşma sınıfı **2021'de (v2.4.0) yamalandı**. 2026'da atanan ve ≤2.8.0'ı etkileyen CVE-2026-116543 **bu sınıf OLAMAZ** — ayrı bir defekttir.
- CVE-2026-116543'ün gerçek doğası için üst-akış danışmanlığı (advisory) gerekir; bu gözetimsiz turda WebFetch `PROVENANCE_REQUIRED` ile engellendi (onaylayacak kimse yok). Dolayısıyla **"bulamadık ≠ yok"**: 116543'ün tam sınıfı **teyit edilmedi**, iddia edilmedi.

**Sonuç:** Bu tur, dürüstçe, 116543'ü değil; kaynaktan kesin tarihlendirilen **#1247 part[8] taşma sınıfını** gerçek Open5GS kodunda yeniden üretir. Yamasız hedef olarak #1247 ÖNCESİ gerçek Open5GS kodu kullanılır.

## 2. Ne derlenir (kaynak sadakati)

Open5GS'in **tamamı derlenmez**. Yalnız iki parça izole edilir:

| Dosya | Kaynak | Değişiklik |
|---|---|---|
| `open5gs_kaynak/multipart_parser.c` + `.h` | Open5GS `lib/sbi/contrib/` (md5 `34ccf733…`, v2.4.0-öncesi ile v2.7.2'de **bire bir aynı**) | yalnız `#include "ogs-core.h"` → `#include "../ogs_shim.h"` |
| `parse_multipart_harness.c` içindeki geri çağrımlar | Open5GS `lib/sbi/message.c` | **bire bir** — iki kip: YAMASIZ = commit `d919b274^` (6a6f2147, 2021-11-16); YAMALI = tag `v2.7.2` (43fa485) |
| `ogs_shim.h` | — | asgari ogs-core eşlemesi (malloc/free, SWITCH/CASE makroları ogs-macros.h'ten bire bir, sabitler message.h'ten). **Zafiyet mantığı shim'de DEĞİL.** |

**Lisans/atıf:** Open5GS **AGPL-3.0**'dır; `contrib/multipart_parser.c` özgün olarak **MIT** (node-formidable, Igor Afonov) ve dosya başlığındaki telif/atıf korunmuştur. Buradaki küçük, değiştirilmemiş alıntı yalnız araştırma/fizibilite içindir; depo gizlidir, başvuru öncesi herkese açık dağıtılmaz. Türev dağıtım yapılacaksa AGPL yükümlülükleri gözetilmelidir.

`parse_multipart` **driver'ı** (boundary çıkarımı + parser init + execute) Open5GS'ten alınmıştır; yalnız execute **sonrası** gelen `parse_json`/`ogs_pkbuf` **kuyruğu** kısaltılmıştır (tam ogs-sbi mesaj yapısı gerektirir; taşma execute **sırasında** olur, kuyruktan önce). Kısaltma dosyada "5GENT: kuyruk kısaltıldı" ile işaretli.

## 3. Çalıştırma

```bash
./derle_calistir.sh          # toolchain kontrol → derle → replay → libFuzzer → sınıflandır
```

Derleme-zamanı kipleri: varsayılan = **YAMASIZ**; `-DFIVEGENT_YAMALI` = **YAMALI**; `-DFIVEGENT_REPLAY` = tek dosyayı bir kez koşan bağımsız `main` (tohum doğrulama).

Tohum biçimi (`tohum_uret.py`): Open5GS `parse_multipart`'ın beklediği gerçek multipart gövdesi — ilk satır boundary olur, bölümler `\r\n--fivegent\r\n` ile ayrılır. 9 bölüm → 9. bölümde `num_of_part==8` → `part[8]` sınır dışı.

## 4. Ölçülen sonuç (bu sandbox, 15 Kasım 2026)

Ham log: `testlogs/open5gs-gercek-2026-11-15.log`.

- **YAMALI (v2.7.2), 3 bölüm:** `num_of_part=3`, çökme yok.
- **YAMALI (v2.7.2), 9 bölüm:** `num_of_part` **8'de kapanır**, **çökme yok** → guard çalışıyor (regresyon ayracının "temiz" tarafı).
- **YAMASIZ (d919b274^), 9 bölüm:** **ASan stack-buffer-overflow**, `on_part_data` (part[] dizisi `data` yığın çerçevesini taşırır).
- **libFuzzer YAMASIZ:** tohum korpusundan çökme **yeniden-bulundu**, çökme artefaktı yazıldı (garantili demo).
- **Hat bileşeni [4] (sınıflandırıcı):** gerçek çökmeyi yapılandırılmış bulguya çevirdi — `stack-buffer-overflow`, READ 8 bayt, suçlu `on_part_data`, stack-hash dedup `e7f6764bd27f`, triaj=triaj-gerekli.

**Dürüst sınır — yığın vs. yığın(heap):** `message.c`'te `multipart_parser_data_t data;` bir **yığın (stack)** yerelidir; taşma ASan'da **stack**-buffer-overflow görünür. (CVE etiketlerinde geçen "heap OOB write" ayrı bir defekte aittir — bkz. §1.) İddia edilen tek şey: #1247 sınıfı gerçek kodda tetiklenir ve guard'lı sürümde tetiklenmez.

## 5. Ek gözlem — YAMALI yapıda ogs_assert/abort (aday yanlış-alarm)

libFuzzer YAMALI yapıyı serbest mutasyonla **ogs_assert**'e düşürür: `on_header_value`'daki `ogs_assert(data->part[...].content_type == NULL)`, bir bölümde **yinelenen `Content-Type` başlığı** gelince başarısız olup `abort()` eder. Bu **bellek bozulması DEĞİL**, bir iddia/abort'tur.

- Bu, literatürün (QuartetFuzz) vurguladığı **"harness hatası / savunmacı abort mı, gerçek güvenlik açığı mı?"** ayrımının somut bir örneğidir — tam da 5GENT bileşeni **[5] doğrulayıcı**'nın ayıklaması gereken türden.
- Tekrar-üretici girdi: `tohum/yamali_ogs_assert_input.bin` (`replay_yamali` ile abort eder).
- **Teyit gerektiren açık soru:** `ogs_assert` üretim derlemesinde de abort eder mi (öyleyse yetkisiz bir istekle NF'yi düşüren bir DoS olabilir), yoksa yalnız hata ayıklama davranışı mı? Teyitsiz; **başvuruya bir iddia olarak GİRMEZ**. Sorumlu ifşa yalnız üst-akış teyidinden ve bir güvenlik mühendisinden sonra düşünülür.

## 6. Yapılmayanlar / sınırlar

- Open5GS'in **tamamı** (NF ikili dosyaları) derlenmedi; UERANSIM kurulmadı. Bu hedef **ayrıştırıcı düzeyi** izolasyondur, uçtan uca NF değil.
- CVE-2026-116543'ün **gerçek sınıfı teyit edilmedi** (advisory indirilemedi). Burada üretilen #1247 sınıfıdır.
- Harness geri çağrımları gerçek; ancak `parse_multipart` **kuyruğu** (parse_json/pkbuf) kısaltıldı.
- `[2]` harness-üreten ajan bu hedefi **otomatik üretmedi**; harness elle, kaynağa sadık yazıldı. Otomatik üretim sonraki adım.
- Sınıflandırıcı stack-hash'i dosya yoluna bağlı değildir ama satır numarasına bağlıdır; farklı derlemede değişebilir.
