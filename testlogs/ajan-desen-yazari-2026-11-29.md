# Ajan desen yazarı — ilk ölçümler (29 Kasım 2026 gece, bulut kum havuzu)

**Kod:** `fivegent/ogrenme/desen_yazari.py`.
- Model, düzeltme öncesi sürümün sabit dosya kümesini işlev hizalı parçalar hâlinde okur: `lib/pfcp/{handler,types,context,util,rule-match}.c`,
  `lib/ipfw/ogs-ipfw.c` ve `src/upf/{n4-handler,context}.c`. Bu küme düzeltmenin dokunduğu dosyalara göre seçilmedi.
- Her parça için en çok 12 bildirimsel öneri döner (JSON). Önerilerin model kodu yoktur, hiçbiri çalıştırılmaz. Beyaz liste ve 5GENT
  kodlayıcısından geçenler canlı UPF'te (ASan+UBSan) denenir.
- **Tur 2:** model kendi önerilerinin aldığı PFCP Cause dizisini görür. Çöken önerilerin ayrıntısı modele GÖNDERİLMEZ.

**Model:** EVREN, birincil glm-5.3. Bu gece servis aşırı yüklüydü: glm-5.3 503, yedekler 429 döndü. Yanıtların çoğu yedek
qwen3.8-flash-next'ten geldi. İlk iki sürümde hangi parçayı hangi modelin yanıtladığı kaydedilmedi; sonrakilerde kaydediliyor.

## Üretim
- **Güncel sürüm `2fb3ad246`:** 28 parça; 113 öneri, 62 geçerli, 61 tekil.
  - Red nedenleri: 32 kodlanamadı, 10 yol, 6 parametre aralığı, 2 hex, 1 boş.
- **Tur 2:** 13 parça; 75 öneri, 42 geçerli, 40 tekil (yinelenen tur 1 önerisi 1).
- **Kör sınav sürümleri:** sürüm başına 34–61 tekil desen. Değişmeyen parçalar önbellekten geldi; örneğin ikinci sürümde 28
  parçanın 22'si.

## Güncel sürüm (`2fb3ad246`) — çökme
| Kol | Desen | Süre | Çökme |
|---|---|---|---|
| Ajan tur 1 | 61 | 92 sn | 0 |
| Ajan tur 2 | 40 | 59 sn | 0 |

**Tur 2 ne değiştirdi:** erken doğrulama reddi ("Mandatory IE incorrect / missing") 9'dan 2'ye indi. Yani öneriler doğrulamayı
daha çok geçti.

## Güncel sürüm — kapsam (llvm-cov, `lib/pfcp`, `src/upf`, `lib/ipfw` bölgeleri)
| Kol | Desen | Kapsanan bölge | Yalnız bu kolun ulaştığı |
|---|---|---|---|
| Katalog v0.1.2 (tüm sınıflar) | 622 | 3159 | 559 (GTP-U alımı, kural eşleme, IPv6 çözme…) |
| Ajan tur 1 | 61 | 2605 | 4 (`parse_sdf_filter`, `update_far_flags`, `upf_sess_add_by_message`…) |
| Ajan tur 2 | 40 | 2554 | 4 (`parse_sdf_filter` 3, `handle_create_urr` 1) |
| Birleşik | — | 3188 | — |

**Dürüst okuma:**
- Ajan, kataloğun ulaşmadığı yalnız 8 bölgeye ulaştı (%0,25).
- Kataloğun özgü bölgelerinin çoğu kullanıcı düzleminde (GTP-U). Ajan şablonları bu sürümde GTP-U adımı içermiyor; bu bir yetenek
  eksiği.
- Desen başına kapsam ajanda yüksek görünüyor, ama bunun çoğu her dizinin ortak yaşam döngüsü kapsamı.

## P17 öncesi sürüm (`d342458d95`) — 34 ajan deseni
7 çökme, hepsi upstream'de düzeltilmiş hatalar:

| İmza | Ne | Not |
|---|---|---|
| `types.c:658` `ogs_pfcp_parse_dropped_dl_traffic_threshold` | **P06** | ajan `handle_create_urr` parçasından kendisi yazdı |
| `types.c:457` `ogs_pfcp_parse_bitrate` | **P08** | ajan `parse_bitrate` parçasından yazdı |
| `ipfw2.c:2871` `fill_ip` ub-shift (2 desen) | `e7f9c5001` / `3c258a041` ile düzeltilen | |
| `ipfw2.c:3299` `add_proto0` ABRT | `1c32777659` ile `456b70dcb0` arasında düzeltilen | |
| `ogs-tlv-msg.c:550` ub-shift (2 desen) | bilinen UB | |

- P17'nin kendisi (`ogs-ipfw.c:73`, yalnız "permit") **bulunamadı**.
- **Dürüstlük:**
  - Model Open5GS'in geçmişini eğitim verisinden biliyor olabilir (ezber riski). Ezber sondası P06 ve P08 için koşuldu:
    - glm-5.3: 28 Kasım'da koşuldu, iki hatada da "hatırlamıyorum / bilmiyorum".
    - qwen3.8-flash-next: 29 Kasım'da koşuldu (yanıtların çoğu bu modelden), aynı yanıt
      (`fivegent/kiyas/ezber_qwen3.8-flash-next_P06P08.json`).
    - Sonda ezberi dışlamaz, yalnız açık bir hatırlama işareti bulamadık.
  - P06 ve P08 kümede bilinen hatalar. Ama ajan onlara ipucu verilmeden, yalnız kaynak parçalarını okuyarak ulaştı.
- **Farklılık ölçütü** (kümenin düzeltme öncesi/sonrası çiftleri, `referans.kos`, 2 tekrar):

| Hata | Ajanın deseni | Öncesi | Sonrası | Not |
|---|---|---|---|---|
| P06 | `handle_create_urr` parçası, gövdesi kısa Dropped-DL-Traffic-Threshold | `bdd9aa9246` 2/2 çöküyor (`types.c:662`) | `924cf71c9d` 2/2 temiz ("Mandatory IE incorrect") | gerekçe doğru: IE uzunluğu denetlenmiyor |
| P08 | `parse_bitrate` parçası, MBR değeri | `1c32777659` 2/2 çöküyor (`types.c:457`) | `afe613a9c5` 2/2 temiz ("Invalid length") | gerekçe başka (40 bit × 1000 taşması); çökme düzeltilen uzunluk denetiminde |

- **Sonuç:** ajan P06 ve P08'i ipucu verilmeden, yalnız kaynak parçalarını okuyarak buldu. "Kör" yazılamaz, çünkü ezber riski
  ölçülmedi ve iki hata da kümede biliniyordu. Karşılaştırma: ajan v0 (dosya ipucuyla, araç döngüsü) Bench-v0'da P01, P12 ve P14'ü bulmuş;
  P06 ve P08'i bulamamıştı.

## 5GENT-Bench (21 hata) — ajan desen yazarı, tur 1 (29 Kasım 23:47 UTC)
- **Yöntem:** her hatanın düzeltme öncesi sürümünde ajan desenleri üretildi ve düz yaşam döngüsünde tarandı (`taban.py --desen
  --desen-siniflar yok --desen-ek-kok`). Her "bulundu" teyit geçişinden geçti (düzeltme sonrası 2 ek tekrar + öncesi 1): beşi de
  tuttu.
- **Sonuç:** 5 / 21 farklılık ölçütünü sağladı.
  - Çökme beklenen hata yerindeyse sayıldı:
    - **P08:** `types.c:457`, `parse_bitrate`;
    - **P12:** `handler.c:523`, DNS etiketli Network Instance;
    - **P14:** `types.c:314/319`, `parse_sdf_filter`.
  - Hedef hata sayılmayanlar:
    - **P05:** çökmeler başka dosyalarda (`types.c:457/658`, `ogs-ipfw.c:83`, `ogs-tlv.c:37`). P05'in düzeltmesi Aralık 2024
      düzeltmelerinin toplu commit'i; ölçüt başka hataları sayıyor.
    - **P21:** çökme `src/upf/context.c:735` ve `ipfw2.c:3299`. Beklenen `decode_ipv6_header` değil. P21'in düzeltmesi bir
      birleştirme commit'i; tablo `src/upf/context.c` dosyası düzeltmede olduğu için "hedef dosyada" diyor, ama işlev farklı.
- **Dürüst sayı: 3 / 21 hedef hata** (P08, P12, P14).
- **Karşılaştırma:**

| Yöntem | Hedef hata | Token | Not |
|---|---|---|---|
| Ajan v0 (dosya ipucu, araç döngüsü, 28 Kasım) | 3 / 18 (P01, P12, P14) | 11,2 M | |
| Ajan v0.1–v0.3 (zor alt kümeler) | 0–1 | 1,2–5,9 M | |
| Desen kataloğu v0.1.1 | 18 / 21 | — | kıyas görüldükten sonra yazıldı |
| **Ajan desen yazarı, tur 1** | **3 / 21** (P08, P12, P14) | **0,26 M** (Bench sürümlerindeki yeni çağrılar; önbellekle). Gecenin tüm üretimi, 35 sürüm: ≈0,95 M | ipucu yok, kümeye göre ayarlanmadı |

- **Okuma:**
  - Ajan desen yazarı, ajan v0 ile aynı sayıda hedef hatayı yaklaşık 40 kat az token ile buldu (0,26 M ve 11,2 M; gecenin tümü sayılsa 12 kat). Bunu dosya ipucu olmadan yaptı.
  - Katalog açık ara önde. Ajan kataloğun yerini tutmuyor; değeri, katalogda olmayan değer anlamını önermesinde.
  - Rastlantısallık var. P06'yı P17 sürümünün desenleriyle bulmuştu (farklılık 2/2), kendi sürümünün desenleriyle bulamadı.
    Tek tekrar; k = 3 tekrar gerekli.

## Kör sınav v1 — ajan kolu
Sonuçlar `testlogs/kor-sinav-v1-sonuc-2026-11-30.md` dosyasında; dondurulmuş katalog koluyla yan yana.
