# kapsam_disi — [2] ajanı: OSS-Fuzz kapsamı DIŞI harness üretimi demosu

Bu dizin 5GENT hat bileşeni **[2] Harness Üreten Ajan**'ın özgün değer
iddiasının somut, çalışan bir örneğidir: ajan, **"doğrudan"
`(const uint8_t*, size_t)` OLMAYAN** — bir çıktı yapısına yazan — gerçekçi bir
imza için libFuzzer harness'ini **otomatik** üretip derler.

## Neden "kapsam dışı"?
15 Kasım gece 4 bulgusu (bkz. `docs/DURUM.md`, `docs/plan/PROJE-PLANI.md`
§6): Open5GS'in kendi 5G çekirdek ayrıştırıcıları (pfcp/nas-5gs/gtp/ngap/s1ap/
sbi) `tests/fuzzing/` altında **zaten harness'li** ve OSS-Fuzz/CIFuzz'da
koşuyor. Dolayısıyla 5GENT'ın [2] ajanının değeri bu kapsamın **dışıdır**:
in-tree harness'i olmayan hedefler. Bu demo o "dışı" asgari ve güvenli biçimde
örnekler.

## DÜRÜST SINIR
`tlv_ayikla.c` **SENTETİK**'tir (gerçek Open5GS kodu değil). Tek amacı ajanın
çok-imzalı üretim yeteneğini göstermektir; bir güvenlik bulgusu ya da "yeni
açık" iddiası DEĞİLDİR. Modellenen hata sınıfı (uzunluk-önekli kaydın sabit
tampona sınır-denetimsiz kopyalanması) 5G çekirdek IE ayrıştırıcılarında sık
görülen desenin soyutlamasıdır.

## Dosyalar
- `tlv_ayikla.h` / `tlv_ayikla.c` — çıktı-argümanlı imzalı sentetik hedef.
  `-DTLV_YAMALI` guard'ı açar (regresyon ayracı).
- `derle_calistir.sh` — uçtan uca: [2] ajanı harness üretir+derler → YAMASIZ
  hedefte libFuzzer taşmayı yeniden bulur → YAMALI hedefte bulmaz.
- `tohum/kucuk_tlv.bin` — asgari tohum (geçerli küçük TLV).

## Koşum
```
cd fivegent/hat/hedefler/kapsam_disi && ./derle_calistir.sh
```
Araç gereksinimi: clang + ASan runtime + libFuzzer. Taze sandbox'ta ASan
runtime yoksa: `apt-get update && apt-get install -y libclang-rt-18-dev`.

## Hat testi
`fivegent/hat/testler/test_harness_ajani.py` (12/12): üç imza şekli
(dogrudan / cikti_argumanli / c_dizge) çözümleme + üretim + bu hedefte uçtan
uca derleme/çökme/regresyon.

## Desteklenen imza şekilleri ([2] ajanı, şablonla; LLM'siz)
| şekil | imza | sarma |
|---|---|---|
| `dogrudan` | `fn(const uint8_t*, size_t)` | doğrudan çağrı |
| `cikti_argumanli` | `fn(const uint8_t*, size_t, OUT*)` | yığında `OUT` sıfırlanır, `&out` geçilir |
| `c_dizge` | `fn(const char*)` | fuzz baytları NUL-sonlu tampona kopyalanır |

Bunların DIŞINDAKİ imzalar (çok-argümanlı, geri-çağrımlı, bağlam-kurulumlu)
`harness_ajani.py` içinde işaretli **LLM yuvasına** düşer — kod-yetenekli model
gerektirir; iskelette şablonla karşılanmaz (dürüst sınır).
