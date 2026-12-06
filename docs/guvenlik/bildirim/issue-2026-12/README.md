# Open5GS bildirimi — 3 Aralık 2026 (issue + PR paketi)

**Durum:** 4 issue AÇILDI (3 Aralık 2026, 16:10 civarı). 4 PR da açıldı (#5237–#5240).
- Bakımcı (Sukchan Lee) e-postaya "lütfen issue kullanın" diye yanıt verdi (Sudenur, 3 Aralık).
- Kanal: github.com/open5gs/open5gs → Issues → New issue → "Bug report"; ardından kendi fork'undan PR.

## Paket
| # | Issue/PR metni | Yama | Bulgu |
|---|---|---|---|
| 1 | `01-fqdn-parse-input-bound.md` | `01-fqdn-parse-input-bound.patch` | B1 |
| 2 | `02-remote-f-teid-length.md` | `02-remote-f-teid-length.patch` | B3 (a2b9156eb'den sonraki koda göre yeniden yazıldı) |
| 3 | `03-framed-route-signed-shift.md` | `03-framed-route-signed-shift.patch` | B4 (6 ifade; önceki yamada eksik kalan 2 arama işlevi eklendi) |
| 4 | `04-sock-socket-uaf.md` | `04-sock-socket-uaf.patch` | B5 |

- **B2 gönderilmiyor:** bakımcı 3 Aralık'ta `7fa3cb000` ("sbi: handle late responses after transaction owner removal", #5221) ile
  UDM, PCF ve NSSF'te alanları kaldırma ya da serbest bırakmadan önce okuyacak biçimde düzeltti. Bu düzeltmenin e-postamızla ilişkisi
  bilinmiyor; #5221 başka birinin AMF issue'su. "Bizim bildirimimizle düzeltildi" yazılmaz.
- **B6 gönderilmiyor:** bugünkü kodda yeniden doğrulanmadı.

## Doğrulama (3 Aralık 2026, bulut kum havuzu)
- **Taban:** `v2.8.0-545-g768177252` (main, 3 Aralık).
- **Uygulanma:** dört yama tek tek ve birlikte uygulanıyor.
- **Derleme:** clang, ASan+UBSan, `-fno-sanitize=alignment,function -fno-sanitize-recover=undefined`. Hedefler UPF, SMF (lib/pfcp
  dahil), tests/unit, tests/core; hata yok.
- **Open5GS birim testleri (`tests/unit/unit`):** "All tests passed". Buna `pfcp-rule-test` dahil; bu test #5183 için B3'ün işlevini
  sınıyor.
- **Open5GS çekirdek testleri (`tests/core/core`):** `socket-test` dışında hepsi geçti. `socket-test` bu ortamda IPv6 olmadığı için
  düşüyor: test `ogs_sock_destroy(NULL)` çağırıyor; yamadan bağımsız.
  - Aynı test yamasız sürümde (2fb3ad246) **B5'i ASan heap-use-after-free olarak üretiyor** (`ogs-socket.c:92`). Yamalı sürümde ASan
    raporu yok.
- **B4, canlı ASan+UBSan UPF**, tek IPv4 Framed-Route'lu oturum + G-PDU + Heartbeat + silme:
  - yamasız (2fb3ad246; `src/upf/context.c` o tarihten beri aynı): 2/2 `context.c:641` ub-shift;
  - yamalı: 2/2 temiz, tüm yanıtlar "Request accepted / Heartbeat Response".
- **B1, mantık benzetimi** (işlevin birebir Python karşılığı; 1–6 bayt, etiket uzunluğu 0–6, tüm girdiler):
  - yamasız: 4681 girdide 1 baytlık girdi dışı okuma;
  - yamalı: 0.
  - Önceki ölçüm: yerel yama 19,8 M girdiyle farklılık testinden geçmişti.
- **B3:** derlendi; birim testi geçti. SMF canlı koşturulamadı (MongoDB/NRF yok). Issue'da bu açıkça yazıyor.

## Düzeltme notu
2 Aralık e-postasında B1, "sıfır uzunluklu etiketten sonra" olarak anlatılmıştı. Tam koşul daha geneldir: bir etiket, girdide tam 1
bayt kalarak biter ve o son bayt uzunluk 1 olarak okunur. Sıfır uzunluklu etiket bunun yalnız bir örneği. Issue metni doğru koşulu
yazıyor.

## Açılan issue'lar
| # | Issue | Adres |
|---|---|---|
| 1 | #5233 | https://github.com/open5gs/open5gs/issues/5233 |
| 2 | #5234 | https://github.com/open5gs/open5gs/issues/5234 |
| 3 | #5235 | https://github.com/open5gs/open5gs/issues/5235 |
| 4 | #5236 | https://github.com/open5gs/open5gs/issues/5236 |

## Açılan PR'lar
| # | PR | Adres |
|---|---|---|
| 1 | #5237 | https://github.com/open5gs/open5gs/pull/5237 |
| 2 | #5238 | https://github.com/open5gs/open5gs/pull/5238 |
| 3 | #5239 | https://github.com/open5gs/open5gs/pull/5239 |
| 4 | #5240 | https://github.com/open5gs/open5gs/pull/5240 |
