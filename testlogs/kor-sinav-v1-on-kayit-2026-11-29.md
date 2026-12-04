# Kör sınav v1 — ön kayıt (29 Kasım 2026, koşumdan ÖNCE yazıldı)

Amaç: modelsiz yöntemlerin (dondurulmuş desen kataloğu v0.1.2) daha önce görmediğimiz, düzeltilmiş UPF hatalarını bulup
bulamadığını ölçmek. Bu dosya ve `fivegent/kiyas/kume_kor_v1.json` sınav koşulmadan önce commit'lendi. Sonuçlar ayrı dosyaya
yazılacak; katalog sonuçlar görüldükten sonra değiştirilmeyecek.

## Seçim kuralı
- **Aralık:** 2024-06-01 ile `2fb3ad246` arası.
- **Dokunduğu yer:** `src/upf`, `lib/pfcp` ya da `lib/ipfw`.
- **Konu satırı:** çökme / doğrulama sözcüklerinden birini içeriyor (tam düzenli ifade JSON'da).
- **Çıkarılanlar:**
  - 5GENT-Bench-v0 hataları, `disarida` listesi ve ek hatalar;
  - yalnız `lib/gtp`'ye dokunanlar (GTP-C, UPF dışı);
  - P17 ölçümünde görülen üç IPFW düzeltmesi (`d13daddc0`, `e7f9c5001`, `3c258a041`);
  - assert ekleyen `525695501`.

## Küme (12)
| No | Düzeltme | Tarih | Konu | Önceden görüldü mü |
|---|---|---|---|---|
| K01 | e9679ff184 | 2026-11-29 | upf: release newly created sessions on PFCP establishment rejection | hayır |
| K02 | 00c0b10a4d | 2026-11-27 | upf: reject unsupported query URR in session modification requests | hayır |
| K03 | 619ce17ae4 | 2026-09-07 | Preserve rules on rejected PFCP modification | hayır |
| K04 | 773117aa54 | 2025-12-05 | Validate zero-length and invalid F-TEID | hayır |
| K05 | 78ea40881c | 2025-05-09 | [ipfw2] override errx() to prevent exit on error | hayır (ama metin-dilbilgisi sınıfı IPFW'yi hedefliyor) |
| K06 | 32cf4daf3a | 2025-02-02 | Improve PFCP Message Validation (fragmentation) | hayır |
| K07 | c7c131f8d2 | 2025-12-30 | avoid fatal asserts on pool and timer exhaustion | hayır |
| K08 | 8f25f3beaf | 2026-08-07 | Validate F-TEID length in PDR handling | 5GENT tarihî küme README'sinde |
| K09 | 3706479582 | 2025-05-05 | [ipfw] guard token parsing loop against buffer overflow | 5GENT tarihî kümesinde |
| K10 | 78a993c486 | 2025-01-16 | [pfcp] fix use-after-free error | 5GENT tarihî kümesinde |
| K11 | 90cb00ced3 | 2025-04-09 | Always make fqdn a NULL terminated string | Bench-v0 dosyalarında |
| K12 | 2ce9f2b27e | 2024-12-25 | Fix overflow issue of adjusting the URR access | Bench-v0 dosyalarında |

Kör sayılan yalnız K01–K07. K08–K12 ayrı raporlanır.

## Ölçüt
- **Yöntem:** `taban.py --kume kume_kor_v1.json --desen --desen-siniflar tum` (düz yaşam döngüsü, tüm sınıflar).
- **Bulundu:** düzeltme öncesi çöker, sonrası çökmez **ve** çökme düzeltmenin dokunduğu `.c` dosyalarındadır.
- **Kâhin:** yalnız çökme ve sanitizer. Mantık hataları (kural koruma, sızıntı, yanlış Cause) bu kâhinle görülmeyebilir; bunlar
  "kâhin dışı" diye ayrı sayılır. Sınıflandırma sonuçtan önce, yalnız konu satırına göre yapıldı:
  - **çökme beklenir:** K04, K05, K06, K07, K09, K10, K11, K12;
  - **kâhin dışı olabilir:** K01 (sızıntı), K02 (red), K03 (mantık), K08 (doğrulama; çökme belirsiz).
- **Ön tahmin (yazılı, sonuçtan önce):** kör K01–K07 içinde en çok 1–2 bulunur. Havuz/zamanlayıcı tükenmesi (K07) ve parçalama
  (K06) tek mesajlık desen yaşam döngüsünün erişemeyeceği durumlar istiyor.

## Koşum sırasında değişen araç (29 Kasım 22:51 UTC, sonuçtan önce kayda geçti)
- **Değişiklik:** `durumlu_tarama` geç ölüm atfı düzeltildi (commit `fd5177e`). Çökme taze süreçte tekrarlanmazsa önceki dizi
  denenir; aynı konumda çökerse bulgu ona atanır.
- **Nedeni:** K05 koşumunda `errx → exit` yolunda süreç bir sonraki dizide ölü bulundu; yeniden oynatmada temiz görünen 19 satır
  çıktı.
- **Kapsam:**
  - Katalog kolunda K01–K06 eski kodla, K07–K12 yeni kodla koşuldu.
  - Ajan kolu K01 eski kodla, K02–K12 yeni kodla koşuldu.
  - Değişiklik yalnız yeniden üretilemeyen çökmeleri yeniden atar; desenleri ve ölçütü değiştirmez.
- **Sonradan çözümleme:** K05 ve K06 yeni kodla ayrıca koşulacak ve ayrı sütunda raporlanacak.
