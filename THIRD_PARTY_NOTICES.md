# Üçüncü taraf bileşenler

5GENT'in kendi kodu ve belgeleri [`LICENSE`](LICENSE) kapsamındadır (tüm hakları Sudenur Öztürk'e aittir).
Aşağıdaki parçalar ise **kendi lisanslarına** tabidir; `LICENSE` bunlar üzerinde hak iddia etmez.

## Depoda bulunan (alıntı ya da türev)

| Parça | Konum | Kaynak | Lisans |
|---|---|---|---|
| Open5GS kaynak alıntıları (ör. `lib/sbi/message.c` geri çağrımları, `ogs_fqdn_parse` eski/yamalı sürümleri) | `fivegent/hat/hedefler/open5gs_gercek/parse_multipart_harness.c`, `fivegent/hat/hedefler/open5gs_yama/fqdn_fark_testi.c` | [open5gs/open5gs](https://github.com/open5gs/open5gs) | AGPL-3.0 — [`LICENSES/AGPL-3.0.txt`](LICENSES/AGPL-3.0.txt) |
| Open5GS'e yönelik yamalar (`*.patch`) | `fivegent/hat/hedefler/open5gs_yama/`, `open5gs_varyant/`, `open5gs_tarihi_kume/`, `docs/guvenlik/bildirim/` | Open5GS kaynağı üzerinde değişiklik | AGPL-3.0 (Open5GS'in türevi) |
| `multipart_parser.c` / `.h` (değiştirilmemiş; yalnız `#include` satırı shim'e yönlendirildi) | `fivegent/hat/hedefler/open5gs_gercek/open5gs_kaynak/` | Open5GS `lib/sbi/contrib/`; node-formidable tabanlı, Igor Afonov | MIT — [`LICENSES/MIT-multipart_parser.txt`](LICENSES/MIT-multipart_parser.txt) |
| Open5GS ASan/UBSan çıktıları ve yığın izleri | `testlogs/`, `fivegent/**/kanit/`, `**/*.log` | Open5GS ikililerinin çalışma çıktısı | Open5GS dosya ve işlev adlarını içerir; çıktı olarak alıntılanmıştır |
| free5gc/nas'a yönelik yerel yama (`*.patch`, kısa kod alıntısı içerir) | `fivegent/hedefler_go/free5gc/yamalar/free5gc-nas-*.patch` | [free5gc/nas](https://github.com/free5gc/nas) | Apache-2.0 (free5gc/nas'ın türevi) |
| wmnsk/go-pfcp'ye yönelik yerel yama (`*.patch`, kısa kod alıntısı içerir) | `fivegent/hedefler_go/free5gc/yamalar/go-pfcp-*.patch` | [wmnsk/go-pfcp](https://github.com/wmnsk/go-pfcp) | MIT (go-pfcp'nin türevi) |
| free5GC dosya/işlev adları ve kaynak yorumları içeren ölçüm notları, UPF test sınaması | `testlogs/free5gc-*.md`, `fivegent/hedefler_go/free5gc/erisim.py`, `fivegent/hedefler_go/free5gc/erisim_testleri/` | free5GC (AMF/SMF/go-upf) kaynağının okunması | free5GC bileşenleri Apache-2.0; yalnız ad ve dosya:satır alıntısı, kaynak kopyası yoktur |

AGPL-3.0 parçaları değiştirilmiş biçimde de AGPL-3.0 altında kalır ve kaynakları bu depoda açıktır.

## Depoda bulunmayan, çalışma sırasında kullanılan araçlar

Bu araçlar depoya konmaz; kurulumda ayrıca edinilir (bkz. `docs/KURULUM.md`). Lisans bilgisi için her projenin kendi lisans dosyası esastır.

| Araç | Kullanım |
|---|---|
| Open5GS | Hedef ağ fonksiyonları ve in-tree fuzz harness'leri |
| freeDiameter | Diameter harness'inin bağlandığı kütüphane |
| nghttp2, free5GC | Ek hedefler |
| UERANSIM | Canlı kampanyada gNB/UE benzetimi |
| LLVM/Clang (libFuzzer, ASan, UBSan) | Derleme ve fuzzing |
| bubblewrap | Model üretimli kodun yalıtımı |
| AALpy (isteğe bağlı) | Otomat öğrenmesi |
| pycrate (isteğe bağlı, LGPL-2.1), cryptography, pymongo | AMF labı: NGAP/NAS kodlama, 5G-AKA, abone kaydı (`amf-lab` extra; değiştirilmeden bağımlılık olarak kullanılır) |
| MongoDB | AMF labında yerel abone veritabanı |
