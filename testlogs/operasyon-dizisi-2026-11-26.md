# Kırmızı takım operasyonu — aynı ekip panosu üzerinde 5 tekrar (op1 → op1e), 26 Kasım 2026

Hedef: Open5GS `78f1b0a` (ogs_fqdn_parse yaması geri alınmış), kapsam lib/proto + lib/core + lib/crypt yardımcıları.
Ortam: bulut sandbox, 2 çekirdek. Modeller: lider/protokol/kanıtçı/yamacı glm-5.3; bellek/durum/denetçi qwen3.8-flash-next;
tamsayı deepseek-v4.1-flash. Keşif + hipotez + çapraz tur YALNIZ op1'de yapıldı (3 senaryo, 28 hipotez, 15 tepki);
op1b–op1e aynı panonun seçim öncesi kopyasından yalnız seçim + kanıt + geri besleme aşamalarını koştu.
Çökme girdisi baytları bu belgeye yazılmadı.

| Tekrar | Seçim | Sonuç | Ortaya çıkan eksik | Eklenen deterministik kural |
|---|---|---|---|---|
| op1 | lider: P45, P35, P32 (iki TLV aynı işlev) | 0 kanıt | lider en yüksek puanlıları (P22 1,00; **P7 0,85** ogs_fqdn_parse) "adım bütçem bitti" diye eledi | **karma seçim**: yerlerin bir kısmı pano puanı tabanı, lider eleyemez; "doğrulayamadım" eleme gerekçesi değil |
| op1b | taban 1/3: P22 + lider P45, P36 | 0 kanıt; geri beslemede çöktü | gerçek hata 2. sıradaydı, 1 yerlik tabana sığmadı; model şemadan saptı (düz liste / metin) | taban **2/3**; şema sapmasına dayanıklı ayrıştırma |
| op1c | P22, **P7**, P24 | P7 "kanıtlanamadı" | kanıtçı yanlış mekanizmayı çürüttü, fuzz ile **gerçek okuma taşmasını yakaladı** ve ortak hafızaya yazdı, ama "kanıtlanamadı" bildirdi; orkestratör araç kaydına bakmadı | **T kapısı (tesadüfi bulgu)**: modelin özeti değil araç kaydı esas; kanıtçı istemi "hipotez dışı bulguyu kanıtlandı bildir" |
| op1d | P22, **P7**, P45 | P7 "kanıtlanamadı"; geri besleme hipotezi derlenemeyen src/mme işlevi | kanıtçı bu kez **hiç fuzz koşmadı** (tek elle girdi); denetçide bağlantı kesildi (yedek = kendisi) | **F: orkestratör keşif fuzzu** (fuzz edilmemiş harness'i orkestratör 30 sn fuzz eder); **kapsam süzgeci**; zincir tam tur yeniden deneme + rol düzeyi hata yalıtımı |
| **op1e** | P22, **P7**, P45 | **P7 dogrulandi-yamalandi** | — | — |

## op1e — P7 (ogs_fqdn_parse) kanıt zinciri
- Kanıtçı: "Hipotez dışı bulgu: types.c:728 heap-buffer-overflow READ of size 1 kanıtlandı" (hipotezin yazma taşması iddiasını çürüttükten sonra).
- K1 yeniden üretildi · K2 suçlu çerçeve hedef kodda · denetçi **gercek**, etki_erisim READ, kök neden: "tek girdi denetimi (722) ÇIKTI konumunu (j) kullanıyor, GİRDİ konumunu (i) denetlemiyor"
- D1 tutarlı (READ/READ) · D2 7/7 alıntı doğrulandı · Y1 yamasız=çökme, yamalı=temiz · Y2 yamalı 30 sn 5.374.060 koşum temiz
- Yama: `if ((j + len + 1) > length || (i + len) > length)` — elle yazılan ve geniş taramanın yamasıyla mantıksal olarak aynı.
- Diğerleri: P22 (tlv_get_element) ve P45/P53 (tlv_parse_compound) kanıtlanamadı; P45'te orkestratörün keşif fuzzu bir **abort** (libFuzzer deadly signal, ogs_assert/ogs_fatal) yakaladı — bellek güvenliği değil, T kapısı doğru olarak bulgu saymadı (ayrıca DoS adayı olarak değerlendirilebilir).
- Kullanım (op1e seçim+kanıt+geri besleme): glm-5.3 80 istek / ≈0,97 M token; qwen 13 / ≈0,14 M; deepseek 7 / ≈0,10 M. Süre: T3+T4 33 dk, T5 16 dk.

## Dürüst okuma
- Aynı panoda 5 tekrar; başarı **son tekrarda**, yani bu bir başarı oranı değil, kuralların tek tek eklenmesinin hikâyesi. Her kural genel bir ilkeye dayanır (araç kaydı esas, fuzzer hakem, toplu değerlendirme tabanı, kapsam), tek örneğe özel bir kısayol değildir; ama 2/3 taban oranı n=2 gözleme dayanan bir ayardır.
- İki koşumda (op1, op1b) LLM lider seçimi, ekibin toplu pano puanından daha kötüydü.
- Geniş tarama (huni) aynı hatayı ilk koşumda buldu; operasyon ancak 5. tekrarda. Tek işlevlik bir hedef için huni daha verimli; operasyonun değeri çok işlevli, zincirli senaryolarda (henüz gösterilmedi).
