# Diameter harness'i — ilk tamamlanan koşum (26 Kasım 2026)

Ortam: izole bulut sandbox, 2 çekirdek, clang 18.1.3, Open5GS `78f1b0a`
(2026-11-25 22:01 +0900, 2.8.0), ASan + libFuzzer + LeakSanitizer.
Kurulum: `kur.sh <open5gs_agaci> <calisma_dizini>` (yapılandırma adı `build-fuzz`;
`../open5gs_fuzz/derle_fuzz.sh` ise `build_fuzz` yazıyor — iki betik birbirine
bağlanırken ad uyuşmuyor, bilinen küçük tutarsızlık).

## Ölçüm
| Koşum | Süre | Girdi | Kenar (cov) | Sonuç |
|---|---|---|---|---|
| 1 (düzeltmesiz harness) | 120 sn | — | — | sızıntı raporu (harness hatası, aşağıda) |
| 2 (`pei` düzeltmeli) | ~150 sn | — | — | kalan sızıntılar başlatma kaynaklı |
| 3 (LSan başlatma muafiyeti) | 150 sn | 6,8 milyon | — | çökme/sızıntı yok |
| 4 | 481 sn | 20,2 milyon (42.062/sn) | 5639 (ft 7971), korpus 276 | çökme/sızıntı yok |

Tepe bellek 488 MB (`-rss_limit_mb=2048`, `-timeout=10`). Kapsam yaklaşık ilk
birkaç dakikada 5639'a ulaştı; sonraki ~15 milyon girdi yalnız korpus küçültme
(REDUCE) üretti: bu harness için kapsam doyuma yakın.

## Dürüst okuma
- "Bulamadık ≠ yok." 20,2 milyon girdide freeDiameter ayrıştırma/sözlük/kural/döküm
  yolunda bellek hatası görülmedi. Bu, yolun güvenli olduğunu göstermez.
- İlk koşumdaki sızıntı bulgusu **bulgu değildir**: `parserules_check_one_rule`
  eksik/fazla AVP için `pei_avp` üretip `pei_avp_free=1` yapıyor; sahibi çağıran
  (bkz. `libfdcore/messages.c:457`). Harness bunu serbest bırakmıyordu. Düzeltildi.
- Kalan sızıntılar `kur()` içindeki tek seferlik başlatmadan geliyordu
  (`fddparse` → `gnutls_x509_crt_list_import2`, `dict_mip6i_init` → `fd_dict_new`);
  girdiye bağlı değil. LSan yalnız başlatmada kapatıldı, girdi yolunda açık.
- Çökme girdisi çıkmadığı için depoya çökme dosyası konmadı.

## Kapsam sınırı ve sıradaki adım
Bu harness yalnız freeDiameter katmanını kapsıyor. 2026 düzeltmelerinin çoğu
Open5GS'in kendi işleyicilerinde (`src/hss/*-path.c`, `src/pcrf/*-path.c`);
oraya ulaşmak için ikinci aşama gerekiyor: işleyici harness'i, MongoDB/veritabanı
çağrıları taklit edilerek. Kapsam doyduğu için sıradaki ölçülebilir kazanç orada.
Ek fikirler (denenmedi): AVP kodu/bayrak sözlüğü, gruplu AVP derinlik tohumları,
3GPP vendor AVP'leri için yapı-farkındalıklı mutasyon.
