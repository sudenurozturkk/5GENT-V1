# Kör sınav v1 — sonuç (bitiş 2 Aralık 2026, bulut kum havuzu, ASan+UBSan UPF)

Ön kayıt: `testlogs/kor-sinav-v1-on-kayit-2026-11-29.md`. Küme: `fivegent/kiyas/kume_kor_v1.json` (K01–K12).
- **Ölçüt (ön kayıtlı):** düzeltme öncesi çöker, sonrası çökmez **ve** çökme düzeltmenin dokunduğu `.c` dosyalarındadır.
- **Teyit:** her farklılık düzeltme sonrası 2 ek tekrar ve öncesi 1 tekrarla (`yeniden_puanla.py --teyit`).
- **Kesinti:** ortam 30 Kasım'dan sonra yeniden başladı. Katalog kolunda K12 ve ajan kolunda K02–K12 2 Aralık'ta aynı kod, aynı
  derlemeler ve aynı (önceden üretilmiş, dondurulmuş) ajan desenleriyle yeniden koşuldu. Model çağrısı yapılmadı.

## Sonuç tablosu
| Id | Önceden görüldü | Katalog kolu (607–622 desen) | Ajan kolu (33–58 desen) |
|---|---|---|---|
| K01 | hayır | yok | yok |
| K02 | hayır | yok | yok |
| K03 | hayır | yok | yok |
| K04 | hayır | yok | yok |
| K05 | hayır | yok (yol tetiklendi, sonraki IPFW hatası maskeledi) | yok |
| K06 | hayır | yok | **farklılık var, ölçüt dışı** (aşağıda) |
| K07 | hayır | yok | yok |
| K08 | evet | yok | yok |
| K09 | evet | yok | yok |
| K10 | evet | yok | yok |
| K11 | evet | **bulundu, teyitli** (2/2) | yok |
| K12 | evet | yok | yok |

- **Kör alt küme K01–K07, ön kayıtlı ölçütle: katalog 0/7, ajan 0/7.** Ön kayıttaki tahmin "en çok 1–2" idi; sonuç alt ucun da altında.
- **Önceden görülen K08–K12:** katalog 1/5 (K11), ajan 0/5.

## K11 — katalog kolu
`dns-etiketi` sınıfı, 400 baytlık Node ID (Association Setup ve Session Establishment); çökme `lib/pfcp/util.c:306`, düzeltmenin
dosyasında. Teyit: düzeltme sonrası 2/2 temiz, öncesi çöküyor. K11 önceden görülmüş bir hata (Bench-v0 kümesinde dışlanan); kör değil.

## K06 — ajan kolu (ön kayıt dışı gözlem; sayılmadı)
- **Hata:** `32cf4daf3a`, "[SEC] Improve PFCP Message Validation to Prevent Fragmentation Attacks (#3689)". Düzeltme `lib/pfcp/path.c`
  alım geri çağrısına başlık ve toplam uzunluk denetimi ekliyor; eksik mesaj ayrıştırılmadan atılıyor.
- **Ajanın deseni:** `upf_sess_add` parçasından yazılmış bir Session Establishment önerisi. Düzeltme öncesi `lib/core/ogs-tlv.c:37`'de
  çöküyor, düzeltme sonrası temiz. Teyit: sonrası 2/2 temiz, öncesi çöküyor.
- **Neden sayılmadı:** çökme `ogs-tlv.c`'de, düzeltmenin dokunduğu dosyalarda değil. Öncesi/sonrası arasında yalnız bu commit var;
  farkı bu düzeltme yaratıyor. Mekanizma düzeltmenin hedeflediği sınıfla uyumlu görünüyor: uzunluğu tutarsız mesaj ayrıştırıcıya
  ulaşıyor. Ama ön kayıtlı ölçüt dosya eşleşmesi istiyor; sonuç değiştirilmedi.
- **Başvuruda yazılış:** "ajan, kör bir hatada düzeltmenin ortadan kaldırdığı bir çökmeyi tetikledi (ön kayıtlı ölçüt dışı, ikincil
  gözlem)". "Kör hata buldu" yazılmaz.

## Okuma
- **Katalog:** Bench'te 18/21; görmediği hatalarda 0/7. Bench'e göre ayarlandığı açık; genelleme göstermedi.
- **Ajan desen yazarı:** kör hatalarda ölçütle 0/7, bir ikincil farklılık. Hata başına 33–58 desen ve 1–2 dakika; katalogdan
  yaklaşık 12 kat az desen.
- **Kâhin sınırı:** ASan+UBSan yalnız bellek ve tanımsız davranış hatalarını görür. Kümedeki mantık hatalarını (yanlış eşleme, yanlış
  yanıt) bu kâhin göremez. K01, K02 gibi "çökme 0" satırlarının bir kısmı bundan olabilir; ayrımı yapılmadı.

## Açık işler
- **K05/K06 katalog kolu:** düzeltilmiş geç ölüm atıfçısıyla yeniden koşum (ön kayıtta duyuruldu; sonradan analiz olarak işaretlenecek).
- **Ajan kolu k=2:** model gerekiyor. EVREN 2 Aralık'ta bağlantıyı kopardı; erişim durumu belirsiz.
