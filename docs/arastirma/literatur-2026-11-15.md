# 5GENT — Literatür ve Durum Taraması (15 Kasım 2026)

Çalışma adı: **5GENT**. Tema: Siber Güvenlik ve Dijital Güven. Odak: Telekomünikasyon.
Fikir: Açık kaynak bir 5G çekirdeğinin (öncelikle Open5GS) protokol ayrıştırıcılarını izole bir ortamda otonom biçimde test eden, fuzz koşum takımını (harness) kendi yazıp çökmeleri sınıflandıran ve tekrar üretilebilir güvenlik raporuna çeviren bir **agentik ön-denetim hattı**.

Bu belge üç disiplini ayrı ayrı tarar (telekom, fuzzing/yazılım güvenliği, yapay zekâ/agentik keşif), sonra boşluk analizi ve öğrenilmesi gerekenleri verir. Tüm iddialar kaynaklıdır; abartı yoktur. "Bulamadık" ile "yok" ayrılır.

---

## 0. Yöneticinin özeti (3 cümle)

5G çekirdek fuzzing'i olgun bir akademik alandır ve Open5GS/free5GC gibi açık kaynak çekirdeklerde gerçek, kritik bellek açıkları (buffer overflow, use-after-free, out-of-bounds write) düzenli olarak bulunuyor. Son iki yılda bu işlerin en güçlüleri (RANsacked, CoreCrisis, iFinder) yüzlerce yeni CVE çıkardı; dolayısıyla "fuzzing'in kendisi" özgün bir katkı değil. **5GENT'in özgün katkısı fuzzing değil, agentik orkestrasyondur**: koşum takımı üretimi + çökme sınıflandırma + yanlış-alarm ayıklama + sorumlu raporlamanın, telekom operatör süreçlerine oturacak tekrar üretilebilir bir hatta dönüştürülmesi — ki literatürdeki en büyük acı tam olarak yanlış alarm ve bakımcı güvenidir. **GÜNCELLEME (§8.5):** iFinder (2026) agentik + telekom + Claude keşfini zaten yaptı; dolayısıyla "agentik orkestrasyon" tek başına da özgün değil. 5GENT'in dürüst ayrımı daha dar: bellek-güvenliği + otomatik harness üretimi + çok-mesajlı/stateful + bakımcı-güvenilir triaj'ın operatör yayın-öncesi kalite kapısına entegrasyonu (araştırma-önceliği değil, mühendislik + süreç).

---

## 1. Telekom tarafı — 5G çekirdek mimarisi ve saldırı yüzeyi

### 1.1 Protokoller ve arayüzler
5G çekirdeği (5GC) servis tabanlı mimaridir (SBA). Kritik protokoller ve saldırı yüzeyi:
- **NGAP** (Next Generation Application Protocol): gNB ↔ AMF arası kontrol düzlemi; ASN.1 kodlamalı. RAN'dan çekirdeğe giren ilk kapı.
- **NAS** (Non-Access Stratum): UE ↔ AMF; ASN.1 **değil**, el yazımı bit-seviyesi kodlama — bu yüzden ayrıştırıcıları daha kırılgan. AMFuzz çalışması çökmelerin NAS PDU'larında yoğunlaştığını, NAS'ın NGAP'tan daha çok hata ürettiğini raporluyor (karmaşık, ASN.1 olmayan biçim). (dl.ifip.org/db/conf/wons/wons2024/1570975575.pdf)
- **PFCP** (Packet Forwarding Control Protocol): SMF ↔ UPF; oturum kurulumu. Open5GS'te PFCP oturum kurulumunda yığın taşması tarihsel örnek (CVE-2021-41794).
- **GTP-C / GTP-U**: tünelleme; ayrıştırıcı desenkronizasyonuna yatkın, bellek güvenliği sorunları doğurabiliyor (iFinder bulguları).
- **SBI / HTTP-2**: NF'ler arası REST+HTTP/2; `parse_multipart()` gibi yerler gerçek yığın taşması çıkardı (Open5GS CVE-2026-116543).

### 1.2 Hedef uygulamalar
- **Open5GS** — C ile yazılı (bellek güvenliği gerçek bir risk); 4G+5G; en çok fuzz'lanan açık kaynak çekirdek. **Birincil hedefimiz.**
- **free5GC** — Go ile yazılı (bellek güvenliği farklı: nil-pointer panic, slice overflow, resource exhaustion ağırlıklı). İkincil / karşılaştırma hedefi.
- OAI (OpenAirInterface), Magma, SD-Core, eUPF — literatürde geçen diğer açık kaynak çekirdekler.
- Test ortamı: UERANSIM (sahte gNB/UE) ile NGAP/NAS mesajı üretme standart yöntem.

### 1.3 Neden önemli (operatör bağı)
Çekirdek yazılımı yayına çıkmadan RAN-çekirdek arayüzleri "örtük güvenli" varsayılıyordu; artık buluta taşındıkça bu varsayım geçersiz (iFinder). Operatör, bu yazılımları sahaya almadan önce otomatik bir ön-denetimden geçirebilirse, kritik açıklar üretime çıkmadan yakalanır. Turkcell'e anlatımı budur: **"operatörün çekirdek yazılımındaki açığı, yayına çıkmadan bulan bir ön-denetim hattı."**

---

## 2. Siber güvenlik tarafı — fuzzing temelleri ve state-of-the-art

### 2.1 Temel teknikler (öğrenilmesi gereken omurga)
- **Coverage-guided greybox fuzzing (CGF)**: AFL / AFL++ ve libFuzzer; kod kapsamını geri besleme olarak kullanıp girdileri evrimleştirir. AFL++ "fuzzing araştırmasının artımlı adımlarını" birleştiren fiili standart.
- **Sanitizer'lar**: AddressSanitizer (ASan) bellek hatalarını (overflow, UAF) çökmeye çevirir; MSan (ilklenmemiş okuma), UBSan (tanımsız davranış). Fuzzing için `-fno-sanitize-recover=all` ile derlenir. Çökme çıktısının okunması: `#0` çerçevesi = hata noktası (dosya+satır), "allocated by / freed by" = tahsis/serbest bırakma noktası; READ/WRITE ve boyut sömürülebilirlik katmanını belirler.
- **Crash minimizasyonu**: libFuzzer `-minimize_crash=1` ile girdi en küçük tekrar-üreten biçime indirgenir.

### 2.2 Stateful (durumlu) protokol fuzzing — bizim için kritik
Protokol sunucuları durumludur: aynı mesaj iki kez gönderildiğinde farklı davranır. Düz CGF bunu kaçırır.
- **AFLNet** (ICST'20, "five years later" FSE'25): ilk kod+durum kapsamı güdümlü protokol fuzzer'ı; yanıt kodunu durum göstergesi sayar, çalışırken bir "Implemented Protocol State Machine (IPSM)" inşa eder. Kayıtlı trafikten tohum alır. Eğitimde (Melbourne, CMU) standart. Sınırları: zaman gecikmeleri ve durum sıfırlama scriptleri gerektirir, ağ gecikmesi yüzünden yavaş. (arxiv 2412.20324)
- **SGFuzz** (Stateful Greybox Fuzzing): durum değişkenlerinin aldığı değer dizisini durum göstergesi olarak kullanır; libFuzzer'a göre 33x daha fazla durum dizisi, 2x hızlı aynı kapsam; 12 yeni açık, 8 CVE. (arxiv 2204.02545)
- **SnapFuzz**: ağ fuzzing'inde throughput'u 8.4x–62.8x artırır (hızlı snapshot). StateAFL: durumlu ağ sunucuları için greybox.
- Ders: 5G kontrol düzlemi **durumludur** (kayıt → kimlik doğrulama → güvenlik modu → oturum). İyi sonuç için durum farkındalığı şart.

### 2.3 5G çekirdeğe özel fuzzing çalışmaları (en yakın komşularımız)
Kronolojik ve yaklaşım olarak:
- **5Greplay** (2023): açık kaynak 5G trafik fuzzer'ı; NAS-5G, NGAP, GTPv2, SCTP, DIAMETER paketlerini yakalayıp alanları mutasyona uğratır. Üç kullanım örneği: NAS replay, kötü biçimli NGAP ile DoS, IoT kapsülleme. (arxiv 2304.05719)
- **NGAP partition-weight mutation** (Springer 2022): NGAP için seçimli mutasyon; anomali tetikleme olasılığını artırır.
- **AMFuzz** (WONS'24): FitM (Fuzzer-in-the-Middle) ile gNB-AMF arası NGAP/NAS mutasyonu; 7 bug; çökmeler NAS'ta yoğun.
- **"Toward a Robust Ingress"** (NYCU 2025): FitM mimarisiyle çok-aşamalı 5GC protokol değerlendirmesi; InitialUEMessage/UplinkNasTransport/InitialContextSetup ve NAS Registration/Authentication/Security Mode akışlarında **8 bilinmeyen kusur**. (people.cs.nycu.edu.tw/~chuang/pubs/pdf/2025tr.pdf)
- **MulCovFuzz** (2025): çok bileşenli kapsam güdümlü greybox; GTP, PFCP, DIAMETER, NGAP'ı Open5GS içinde; çok-bileşen etkileşimine bakar.
- **Stateful NGAP methodology** (Sensors, 2026): durumlu fuzzing + şartname güdümlü doğrulama; NGAP'a özel bağlantı/prosedür koşulları.
- **Berserker**: ASN.1 tabanlı RRC fuzzing (4G/5G); ASN.1'den yapı-farkındalıklı mutasyon.
- **RANsacked** (CCS'24, Florida+NCSU): RAN-çekirdek arayüzlerine domain-bilgili fuzzing. **119 zafiyet**; CVE sayısı makalenin kendisinde tutarsız — özette **93 CVE**, girişte **96 CVE** (birincil metinle teyit, 20 Kasım; "97" rakamı HABER başlıklarından gelir, makalede yok). 7 LTE + 3 5G uygulaması (Open5GS dahil). **ASNFuzzGen**: ASN.1 şartnamesini yapı-farkındalıklı fuzz modülüne derler. Altyapı AFL++. (enck.org/pubs/bennett-ccs24.pdf; thehackernews.com/2025/01/ransacked...)
- **CoreCrisis** (USENIX Sec'25): durumlu kara-kutu 5GC fuzzing; önce iyi-huylu girdilerle FSM öğrenir (divide-and-conquer + özellik-güdümlü denklik), sonra tehdit-güdümlü durum-farkındalıklı mutasyonla negatif girdi üretir. 3 açık kaynak + 1 ticari 5GC'de **7 şartname sapması + 13 çökme açığı**. (usenix.org/.../usenixsecurity25-dong-yilu.pdf)

Ders: Bu alan kalabalık ve güçlü. "5G fuzz'ladık" tek başına jüriye özgün gelmez. Katkı, **otonomi ve raporlama hattında** olmalı.

---

## 3. Yapay zekâ / agentik zafiyet keşfi tarafı

### 3.1 Agentik keşfin bayrak örnekleri
- **Google Big Sleep** (Project Zero + DeepMind): Kasım 2024'te ilk gerçek-dünya açığını buldu (SQLite stack buffer underflow); Temmuz 2025'te saldırganların sömürmeye hazırlandığı bir SQLite bellek bozulması açığını (CVE-2025-6965) buldu — "bir AI ajanının vahşi doğada sömürüyü önlediği ilk kez" iddiası. Ağustos 2025'te 20 yeni açık kaynak açığı (FFmpeg, ImageMagick dahil). **Kritik ayrıntı**: raporlamadan önce "insan uzman döngüde" ama her açık AI tarafından insan müdahalesi olmadan bulunup tekrar üretildi. (blog.google, winbuzzer, thehackernews)
- **Project Naptime** (DeepMind, Haziran 2024): LLM'lerin saldırgan güvenlik yeteneklerini değerlendirme çerçevesi (Big Sleep'in atası).
- **DARPA AIxCC** finali: bir AI sistemi, yarışmanın yerleştirdiği açıkların %77'sini ve başka istenmeyen açıkları otonom buldu (International AI Safety Report 2026).
- **iFinder** (arxiv 2607.10315): **çok-ajanlı** kusur keşif ve analiz; 7 çekirdek uygulamasında (Open5GS 5G/LTE, free5GC, OAI, SD-Core, eUPF) **84 bilinmeyen zafiyet, 81 CVE**; GTP-C ve PFCP. 4G açıklarının 5G'ye miras kaldığını gösteriyor. Bu, 5GENT'e en yakın akademik çalışma — çok-ajanlı + telekom çekirdeği.

### 3.2 LLM ile koşum takımı (harness) üretimi
- **OSS-Fuzz-Gen** (Google): LLM ile fuzz-hedefi (harness) üretim çerçevesi; C/C++/Java/Python projeleri için harness üretip OSS-Fuzz platformunda ölçer. **DÜZELTME (20 Kasım, README doğrulaması):** Önceki not bunu "çok-ajanlı; Function Analyzer / Fuzz Driver Generator / Crash Validation ajanları" diye tanımlıyordu — **README bunları ADLANDIRMIYOR, "çok-ajanlı" demiyor ve otomatik çökme-doğrulama adımı tarif etmiyor.** (Bu adlar muhtemelen projenin *makalesinden* geliyor; makale henüz birincil-okunmadı, teyit bekliyor.) README'de doğrulanan: başarı ölçütü "geçerli fuzz hedefi = sıfırdan büyük kapsam artışı"; metrikler derlenebilirlik / çalışma-zamanı çökme / kapsam / insan-harness'ine karşı satır-kapsamı farkı; sonuç (2024-01-31) 297 projeden 1300+ benchmark, 160 C/C++ projesinde geçerli hedef, max %29 satır-kapsamı artışı, 30 yeni hata (1 CVE: CVE-2024-9143 openssl OOB). **Desteklenen modeller Vertex/Gemini/OpenAI GPT — Claude README listesinde YOK.** "generate, then review" deseni README'de bu sözcüklerle geçmiyor. (github.com/google/oss-fuzz-gen)
- **HarnessAgent** (arxiv 2512.03420): 243 OSS-Fuzz hedefinde; C için %87, C++ için %81 üç-atış başarısı; derleme hatası minimizasyonu + sembol kaynağı getirme + sahte-tanım tespiti.
- **QuartetFuzz / "Four Principles"** (arxiv 2605.21824): harness kalitesinin dört ilkesi; fuzzing başlamadan P1–P4 kontrolü. **En önemli bulgu**: 50 OSS-Fuzz bakımcısıyla temasta baskın endişe hız değil **güven** — önceki otomatik araçlar "sanitizer izi meşru görünen ama kök nedeni harness hatası olan" yanlış pozitif seli üretmiş; %58 hiç yanıt vermemiş, %10 reddetmiş. (arxiv 2605.21824)
- Diğer: Sherpa (saldırgan-kontrollü giriş noktası tespiti), PromptFuzz, PromeFuzz, FuzzAgent, LLM4FDG.

### 3.3 Çökme sınıflandırma, deduplikasyon, triaj
- **Igor** (CCS'21): kök-neden kümelemeyle çökme deduplikasyonu; stack-hash yöntemleri bug sayısını 1–2 kat fazla gösterir; CFG benzerliğiyle daha doğru kümeleme.
- **ClusterFuzz / OSS-Fuzz**: endüstriyel ölçekte otomatik bucketing, minimizasyon, issue açma.
- Pratik hat: normalize → sembolize → stack-hash/CFG ile dedup → `-minimize_crash` ile küçült → sömürülebilirlik sezgisi (READ/WRITE, user-controlled, known-vulnerable API) → regresyon mu (git bisect) → sahip atama.
- Sömürülebilirlik katmanları (triaj sinyali, CVE şiddeti değil): UAF READ→MEDIUM (bilgi sızıntısı), stack-buffer-overflow WRITE→MEDIUM+ (yığın düzenine bağlı), heap OOB write→yüksek. Bir güvenlik mühendisi ifşadan önce teyit etmeli.

---

## 4. Gerçek açık örnekleri (demo için "bilinen CVE yeniden-bulma" hedefleri)

Open5GS (C — bellek güvenliği):
- **CVE-2021-41794** — UPF'te PFCP oturum kurulumunda yığın taşması (NCC Group).
- **CVE-2026-82587** — AMF `amf_namf_comm_decode_ue_mm_context_list` bellek bozulması (≤2.7.7; 2.8.0'da düzeldi).
- **CVE-2026-8746** — use-after-free (≤2.7.7).
- **CVE-2026-116543** — `parse_multipart()` yığın OOB write; **boş** multipart boundary ile *lookbehind* arabelleği taşar; **kimlik-doğrulamasız** (1.3.0–2.8.0). TEYİTLİ (20 Kasım, VulnCheck + OffSeq advisory): CWE-787; CVSS 4.0 8.7 (AV:N/AC:L/PR:N/UI:N), 3.1 7.5; kaynak `lib/sbi/contrib/multipart_parser.c` / `lib/sbi/message.c` (v2.8.0); yama commit `6820c2743b5b5e126e3755d2f92dae2b236732df`, GHSA-25v2-v588-jq8g; yayım 26 Ekim 2026. **ÖNEMLİ:** bu açık, prototipin gece-2'de yeniden-bulduğu `part[8]` sınıfından (#1247, 2021'de v2.4.0'da yamalı) FARKLIDIR — ayrı bir hata (boş-boundary/lookbehind). İyi bir bayrak-demo hedefi: güncel, kimlik-doğrulamasız, yüksek şiddet, tek mesaj.
- **CVE-2026-106806** — HTTP/2 SBI sunucusunda bellek tükenmesi (tekrarlı header adları).

free5GC (Go — nil-pointer / slice / resource):
- **CVE-2025-56394** — AMF 5GS mobile identity doğrulaması hatalı → slice reference overflow (buffer overflow, 7.5 High).
- **CVE-2026-443xx** serisi (4.2.2'de düzeldi) — NEF/SMF/UDR'de yetkisiz route grupları, tek istekle nil-pointer panic + bellek-içi topoloji bozulması.
- **CVE-2026-41135** — PCF CORS middleware bellek sızıntısı → DoS.

Demo stratejisi: Bu açıklardan birinin yamalanmamış sürümünü izole ortamda kurup, 5GENT'in insan yardımı olmadan sıfırdan yeniden bulup sınıflandırmasını **garantili demo** yaparız. Yeni bir çökme çıkarsa bonus — başvuruda "yeni açık bulduk" yazılmaz.

### 4.1 Önemli kapsam bulgusu — Open5GS'in kendi OSS-Fuzz koşum takımları (15 Kasım, gece 4)
Open5GS deposu, 5G çekirdek protokol ayrıştırıcıları için **bakımlı libFuzzer koşum takımlarını ZATEN içeriyor**: `tests/fuzzing/` altında `pfcp-message-fuzz.c`, `nas-5gs-message-fuzz.c`, `gtp-message-fuzz.c`, `ngap-message-fuzz.c`, `s1ap-message-fuzz.c`, `sbi-request-fuzz.c` ve diğerleri; ek olarak `.github/workflows/cifuzz.yml` ile **OSS-Fuzz/CIFuzz** CI entegrasyonu (koşum takımlarının bir kısmı AdaLogics imzalı, 2026). Bu, sandbox'ta doğrulandı (klonlanıp derlenip koşturuldu; bkz. `fivegent/hat/hedefler/open5gs_fuzz/`). Sonuç: üç gerçek ayrıştırıcı (PFCP/NAS-5GS/GTP) güncel yamalı 2.8.0'da verilen bütçede çökmedi ("bulamadık ≠ yok").
- **Etkisi:** "Open5GS ayrıştırıcılarına harness yazmak" büyük ölçüde zaten yapılmış. 5GENT'in [2] harness-üreten ajanının pratik değeri bu kapsamın **DIŞI**dır: (a) OSS-Fuzz'da olmayan NF/çekirdek/ayrıştırıcılar, (b) stateless harness'lerin ulaşamadığı **durumlu** derin yollar (§2.2), (c) harness+triaj sürecinin operatör ön-denetim kapısına ürünleşmesi. §5'teki özgünlük konumlaması bununla tutarlı; başvuru metni "harness yazdık" demez, "koşturan + triaj eden + kapsam dışını otomatik harness'leyen orkestrasyon" der.

---

## 5. Boşluk analizi — 5GENT'in özgün katkısı nerede?

Alan dolu; dürüst konumlanma şart. Bizim yapmayacağımız (zaten yapılmış):
- Yeni bir 5G fuzzer mutasyon algoritması (5Greplay, RANsacked, CoreCrisis yaptı).
- "5G çekirdekte açık var" iddiası (yüzlerce CVE mevcut).

Bizim özgün katkımız (savunulabilir):
1. **Uçtan uca agentik hat**: harness üretimi → kampanya koşumu → ASan çökme sınıflandırma → dedup → sorumlu rapor, tek bir otonom akışta ve **telekom çekirdeğine** uygulanmış. iFinder çok-ajanlı ama akademik; OSS-Fuzz-Gen genel yazılım; ikisini telekom ön-denetimine oturtan ürünleşmiş bir hat boşlukta. (Dürüst sınır — §4.1: Open5GS'in *kendi* ayrıştırıcıları OSS-Fuzz'da harness'li; 5GENT'in harness-üretim değeri bu kapsamın dışındaki hedefler/durumlu yollar içindir. Hat, mevcut harness'leri koşturup triaj ederek de değer üretir.)
2. **Yanlış-alarm ayıklama birinci sınıf vatandaş**: literatürün en büyük derdi (QuartetFuzz). 5GENT'in raporu, harness-hatası mı gerçek açık mı ayrımını açıkça yapan bir doğrulama ajanı içerir.
3. **Operatör süreci bağı**: bulgu → CVSS taslağı → yama önerisi → sorumlu ifşa akışı; "güvenlik aracı" değil "yayın öncesi kalite kapısı" çerçevesi.
4. **Tekrar üretilebilirlik ve kanıt**: her bulgu tek komutla yeniden üretilir; jüriye canlı gösterilebilir.

Konumlama cümlesi (başvuru için taslak): *"Açık kaynak 5G çekirdek yazılımlarındaki bellek güvenliği açıklarını, yayına çıkmadan önce otonom bulan, sınıflandıran ve sorumlu biçimde raporlayan bir ön-denetim ajanı."* ("dünyada ilk", "kırılamaz" gibi ifadeler yasak.)

---

## 6. Öğrenilmesi / profesyonelleşilmesi gereken kısımlar

**Telekom:** 3GPP 5GC mimarisi (AMF/SMF/UPF/NRF...), NGAP (TS 38.413) ve NAS (TS 24.501) mesaj yapıları, PFCP (TS 29.244), GTP; UERANSIM ile sahte gNB/UE kurulumu; Open5GS mimarisi ve derleme zinciri.

**Fuzzing / yazılım güvenliği:** AFL++ ve libFuzzer kullanımı; ASan/UBSan ile derleme ve çökme okuma; stateful fuzzing (AFLNet/SGFuzz) kavramları; harness yazımı; crash minimizasyon ve stack-hash/CFG dedup; CVSS temelleri.

**Yapay zekâ / agentik:** agent döngüsü tasarımı (planla–araç çağır–gözlemle); harness üretim ajanı promptlama; çökme doğrulama ajanı (yanlış pozitif ayıklama); OSS-Fuzz-Gen'in Function Analyzer / Crash Validation desenini örnek alma.

**Süreç:** sorumlu ifşa (önce bakımcıya bildir, yama çıkana dek paylaşma); izole/sandbox koşum; etik sınır — yalnız açık kaynak hedef, gerçek operatör ağına asla dokunma.

---

## 7. Kaynakça (erişim: 15 Kasım 2026)

- 5Greplay — arxiv.org/pdf/2304.05719
- AMFuzz (FitM) — dl.ifip.org/db/conf/wons/wons2024/1570975575.pdf
- Toward a Robust Ingress (NYCU, FitM, 8 flaw) — people.cs.nycu.edu.tw/~chuang/pubs/pdf/2025tr.pdf
- MulCovFuzz — researchgate.net/publication/401229860
- Stateful NGAP methodology (Sensors 2026) — doi.org/10.3390/s26175415
- Berserker (ASN.1 RRC) — arxiv.org/pdf/2107.01912
- RANsacked (CCS'24; 119 zafiyet; CVE 93 özet/96 giriş — "97" makalede yok; ASNFuzzGen) — enck.org/pubs/bennett-ccs24.pdf ; thehackernews.com/2025/01/ransacked-over-100-security-flaws-found.html
- CoreCrisis (USENIX Sec'25) — usenix.org/system/files/usenixsecurity25-dong-yilu.pdf
- iFinder (çok-ajanlı, 84 vuln/81 CVE) — arxiv.org/pdf/2607.10315
- AFLNet Five Years Later — arxiv.org/pdf/2412.20324
- SGFuzz (Stateful Greybox) — arxiv.org/pdf/2204.02545
- SnapFuzz — arxiv.org/pdf/2201.04048
- Big Sleep (CVE-2025-6965) — blog.google/innovation-and-ai/technology/safety-security/cybersecurity-updates-summer-2025/ ; winbuzzer.com (20 OSS vuln)
- OSS-Fuzz-Gen — github.com/google/oss-fuzz-gen ; blog.oss-fuzz.com
- HarnessAgent — arxiv.org/pdf/2512.03420
- QuartetFuzz / Four Principles (harness kalitesi, bakımcı güveni) — arxiv.org/pdf/2605.21824
- Igor (crash dedup) — hexhive.epfl.ch/publications/files/21CCS.pdf
- Open5GS CVE'leri — radar.offseq.com, strix.ai, nvd.nist.gov
- free5GC CVE'leri — osv.dev, cvedb.shodan.io, advisories.gitlab.com

> Not (güncel 20 Kasım 2026): §8'deki üç ana kaynak — RANsacked, CoreCrisis, iFinder — ve CVE-2026-116543 bu gözetimli turda birincil kaynaktan (PDF/advisory) **gerçekten indirilip doğrulandı**; düzeltmeler §8'de "TEYİTLİ / [özet] / DÜZELTİLDİ" olarak işaretlendi. En kritik düzeltme: iFinder yalnız mantık hatası bulmuyor (bellek hatası da buluyor) → 5GENT'in özgünlük ekseni "fuzzing+harness üretimi" olarak yeniden kuruldu. 20 Kasım 2. parti: **QuartetFuzz (arXiv 2605.21824) birincil metinle TEYİTLİ** (§8.4; sayılar doğru çıktı, iki ad + probe/çerçeve düzeltildi). **OSS-Fuzz-Gen README doğrulandı** (§3.2; "çok-ajanlı / Function Analyzer / Crash Validation" README'de YOK — düzeltildi, Claude desteklenen modeller listesinde yok). HENÜZ birincil-okunmayan: OSS-Fuzz-Gen *makalesi*, HarnessAgent, AFLNet tam metinleri. CoreCrisis/iFinder PDF'lerinin ikinci yarısı + QuartetFuzz'un ikinci yarısı fetch özetinden geldi; "[özet]" işaretli sayılar tam-metin teyidi bekliyor.

---

## 8. Birincil kaynak derinleştirmesi (15 Kasım 2026, gözetimli tur)

Dört birincil kaynak tam metninden çıkarılan teknik ayrıntı. Kaynak URL'leri §7'de.

### 8.1 RANsacked (CCS'24) — yapı-farkındalıklı bellek fuzzing'i
> Künye (birincil, 20 Kasım): *"RANsacked: A Domain-Informed Approach for Fuzzing LTE and 5G RAN-Core Interfaces"*, Bennett, Zhu, Simon, Kennedy, Enck, Traynor, Butler (Florida + NCSU), ACM CCS '24, DOI 10.1145/3658644.**3670320**. Bölümdeki sayılar enck.org PDF'inden verbatim teyit edildi.
- **PCR (Persistent Channel Reset) harness:** Test edilen bileşene (MM/GW) eşzamanlı bir fuzz iş parçacığı eklenir; AFL++ forkserver'dan girdi okur, her girdi için taze kanal açar, her girdiden önce gerekli kurulumu yapar (MM için S1Setup/NGSetup, GW için PFCP/GTP-C oturum + GTP tünel). Fork başına 1000 yineleme (TEYİTLİ). Fork-server fuzzing'e göre **"up to 100x"** hız (TEYİTLİ, "up to" ibaresiyle). Kapsam kararlılığı: "several MM campaigns above 80%" (önceki "%80+ genel" ifadesi fazla geniş — düzeltildi).
- **ASNFuzzGen:** Rastgele ASN.1 şartnamesini, byte-girdili AFL fuzzer'ları için C modülüne derler. `f` fonksiyonu byte dizisini bellek-içi ASN.1 yapısına → APER kodlar; çıktı **daima sözdizimsel geçerli**. Bit-hassas (PER uzunlukları minimum bitle paketler; byte-hizalı araçlar bunu ifade edemez). Ters fonksiyon `g` ile tohum paketleri girdiye çevrilir. **Önemli sayı:** ham fuzz girdilerinin ~%96'sı ASN.1 çözümlemede başarısız → neredeyse iki kat büyüklükte fuzzing zamanı ziyan; yapı-farkındalık bunu çözer.
- **Yapılandırma:** 512 kampanya × 48 saat, AFL++ 4.04c, 1–100K bayt, her kampanya 1 CPU + Docker.
- **Sonuçlar:** 7 uygulamada **119 zafiyet** (79 MME, 36 AMF, 4 SGW; 25'i kimlik-doğrulama öncesi NAS — hepsi verbatim TEYİTLİ). CVE sayısı makalenin kendisinde tutarsız: **özet 93, giriş 96** (uzlaştırma cümlesi yok; "97" rakamı makalede YOK). **Open5GS: 34 zafiyet** = Tablo 5'e göre LTE 27 (S1AP işleyici **21**, NAS 4, Daemon 1, ASN.1 1) + 5G 5 (NAS 3, NGAP 2) + GTP 2 (önceki "S1AP 23" rakamı Tablo 6'ya dayanıyordu ve verbatim teyit edilemedi; Tablo 5'teki 21 ile değiştirildi). Sınıflar (metin/Tablo 3): **37** bellek bozulması/geçersiz bellek (metin), Tablo 3 toplamları OOB write 16, null deref 15, tip karışıklığı 10, OOB read 5, erişilen assertion 52. ASNFuzzGen **tek başına (regular fuzzing'in bulamadığı) 17 zafiyet** keşfeder (toplam değil — "exclusively").
- **Sınırlar (5GENT için kritik):** (1) **Çok-mesajlı diziler yok** — harness zincir-bağımlı etkileşimleri keşfedemez (açık gelecek iş). (2) **Yalnız C/C++** (AFL++); Go çekirdekler (free5GC, SD-Core) **farklı motor** ister. (3) ASNFuzzGen yalnız geçerli ASN.1 üretir → bozuk-kodlama gerektiren hatalar kaçar. (4) Yalnız RAN-çekirdek arayüzü; NF-içi arayüzler kapsam dışı.

### 8.2 iFinder (2026) — EN YAKIN ÖN ÇALIŞMA, dürüst değerlendirme (20 Kasım'da birincil metinle DÜZELTİLDİ)
> **Düzeltme uyarısı:** Bu bölümün önceki hali (15 Kasım), iFinder'ı "yalnız MANTIK hatası, bellek güvenliği değil" diye tanımlıyordu. Birincil metin (arXiv 2607.10315, 20 Kasım) bunu **YANLIŞLIYOR**. 5GENT'in özgünlük ayrımı bu yanlış eksen üzerine kurulamaz; aşağıda düzeltildi.
- **Künye (birincil):** Başlık *"Understanding Implicit Trust Errors in Core Carrier Networks through Multi-Agent Flaw Discovery and Analysis"*; yazarlar Ziyu Lin, Ziting Wang, Xinfeng Li, Wei Dong, XiaoFeng Wang — **Nanyang Technological University**. Sistem adı iFinder; 4G EPC + 5G çekirdek (PFCP, GTP-C).
- **Mimari:** Her ajan bir LLM oturumu, **Claude Agent SDK** ile (TEYİTLİ, verbatim). "Claude Opus 4.5" yalnız fetch özetinde geçti — tam metinde teyit edilmedi. İki tek-seferlik ön-işleme + 3 ajan: **Discovery** (Grep/Glob/Read ile riskli IE kullanımını bulur, çağrı zincirini geri yürür, denetim eksikse aday işaretler), **Vetting** (adayı 3GPP prosedürüne eşler, ön-koşul mesajlarını kod işleyicilerine bağlar, geniş bağlamla yeniden değerlendirir — kod-şartname çapraz kontrolü), **Exploitation** (saldırı vektörü türetir, uyumlu PoC üretir, **simülatör tabanlı** test ortamında çalıştırır — "konteynerli" ifadesi yalnız özette; "5 yinelemeye kadar" iddiası metinde YOK, metin "sömürülene ya da bütçe tükenene dek" der).
- **Hedef tür (DÜZELTİLDİ):** "iTrue" (örtük güven) zafiyetleri **hem bellek-güvenliği hem mantık** hatalarını kapsar. Metnin kendi örnekleri çökmedir: "out-of-bounds read and crash the UPF", "assertion failure and crash", "segmentation fault", "null pointer dereferences → DoS"; ve "these known issues are **largely memory-safety bugs**". En büyük bilinen-hata kümesi "**12 issues involve malformed messages**" (yani iyi-biçimli-ama-yanlış-durum değil, bozuk girdi ağırlıklı). 6 desen ailesi (TEYİTLİ sayı; adlar Tablo 5/özetten): sözdizimsel/anlamsal/kaynak-erişilebilirliği doğrulama.
- **Sonuçlar:** 7 açık kaynak uygulamada **84 yeni zafiyet, 83 geliştirici onaylı, 81 CVE** (abstract, TEYİTLİ). Dağılım (Tablo 4, fetch özetinden — tam metin teyidi bekliyor): CVE sütunu Open5GS 5G 9, free5GC 12, OAI 5G 11, SD-Core 7, eUPF 5, Open5GS LTE 30, OAI LTE 7 = 81 ✓ (keşfedilen 84, onaylı 83). Protokol 37 GTP-C / 47 PFCP (özet). İki ticari çekirdek de test edildi (CVE-2026-8232/8233).
- **Güvenilmez sayılar:** precision %75 / recall %68 yalnız fetch özetinde (Tablo 1) ve **kendi içinde tutarsız** (recall 68.182% → TP=15; %75 precision ~5 FP ister, ama nihai FP=12 → 15/27≈%55.6; alt-ajan uzlaştıramadı). **Bu yüzden precision/recall başvuruda İDDİA EDİLMEZ.** Vetting FP 62→19, Exploitation 19→12 (özet). Maliyet ~710 sn / ~9.8M token/hedef (özet Tablo 3, bileşenler toplanıyor: 280+230+200 sn, 2.1M+3.3M+4.4M token).
- **5GENT için anlamı (DÜZELTİLMİŞ ayrım):** "Agentik + telekom çekirdeği + Claude" ARTIK ÖZGÜN DEĞİL — iFinder 2026'da yaptı. Ayrım "mantık vs bellek" DEĞİL (iFinder ikisini de bulur). **Dürüst, teyitli ayrım:** iFinder **fuzzing yapmaz ve fuzz harness'i üretmez** — statik Grep/Glob/Read + LLM muhakemesi + PoC üretir (TEYİTLİ, verbatim). 5GENT'in ekseni **koşum-takımı (harness) üretimi + kapsam-güdümlü bellek fuzzing + çok-mesajlı/stateful + bakımcı-güvenilir triaj**. Konumlama §8.5'te buna göre güncellendi.

### 8.3 CoreCrisis (USENIX Sec'25) — stateful demo için yeniden-kullanılabilir reçete
> Künye (birincil, 20 Kasım): *"CORECRISIS: Threat-Guided and Context-Aware Iterative Learning and Fuzzing of 5G Core Networks"*, Yilu Dong, Tianchang Yang, Abdullah Al Ishtiaq, Syed Md Mukit Rashid, Ali Ranjbar, Kai Tu, Tianwei Wu, Md Sultan Mahmud, Syed Rafiul Hussain — **Pennsylvania State University**, USENIX Security 2025. Kod: **Zenodo DOI 10.5281/zenodo.14735880** + GitHub (TEYİTLİ). Not: fetch yalnız ilk ~40K karakteri verbatim okudu; "[özet]" işaretli sayılar tam PDF'den teyit edilmeli.
- **İki adım:** (1) Yalnız iyi-huylu NAS mesajlarıyla iskelet FSM öğrenir (TEYİTLİ); **böl-ve-yönet** — AMF ve SMF ayrı öğrenilip birleştirilir (TEYİTLİ, verbatim); **özellik-güdümlü denklik kontrolü** 3GPP anahtar geçişlerinden (TEYİTLİ) → aynı durum sayısına **~%85–88 daha az sorgu** [özet: free5GC 87.98%, Open5GS 84.92% — tam metinde değil]. (2) **Dinamik iyileştirme:** model testte tam yeniden-öğrenme olmadan güncellenir (TEYİTLİ).
- **Mutasyon:** az-keşfedilmiş durumu seç → erişim dizisini oynat → mutasyonlu mesaj gönder (TEYİTLİ). Sözdizimsel + anlamsal doğruluk düzeyleri verbatim; "3 düzey / yapısal" etiketi [özet]. UERANSIM yapıları/kripto rutinleri [özet]. Negatif test TEYİTLİ.
- **Altyapı (bizim [1] için yol haritası — çoğu [özet], tam metin teyidi bekliyor):** UERANSIM yazılım UE'si (~4000 satır değişiklik) [özet]; TTT öğrenme algoritması [özet, "We use TTT as the learning algorithm"]; ~1200 satır Python denetleyici [özet]; durum sıfırlama = her teste taze SUPI (free5GC restart ~10 sn) [özet]; çökme tespiti = yan-kanal probe mesajları (verbatim "side-channel-based probing messages"; "sessizlik=çökme" [özet]). Tehdit modeli: operatör SIM'li sahte UE, güvenilir gNB (TEYİTLİ, verbatim §3.1).
- **Sonuçlar:** 3 açık kaynak + 1 ticari 5GC'de (isimler Open5GS/free5GC/OAI/Amarisoft [özet]) **13 çökme zafiyeti + 3 mantıksal ihlal + 7 sapma** (abstract TEYİTLİ). Makale-içi tutarsızlık: katkılar listesi "15 exploitable", ifşa bölümü "16 identified" der (3+13=16). Kapsam AFLNet/Boofuzz/Fuzzowski'den yüksek ama en yavaş throughput (Open5GS ~0.218 dizi/sn) [özet].
- **Sınırlar:** yalnız N1-NAS (AMF+SMF) (verbatim); TTT sorgu sınırı "incomplete but observationally correct" FSM verebilir (verbatim kara-kutu sınırı); "çok manuel" ve yanıt-temelli tespit yanlış pozitif/negatif [özet — stated-limitation olarak verbatim bulunamadı].

### 8.4 QuartetFuzz / "Four Principles" — [2] ve [5] için tasarım omurgası (20 Kasım'da birincil metinle TEYİTLİ)
> Künye (birincil): *"Quality-Assured Fuzz Harness Generation via the Four Principles Framework"*, Ze Sheng, Zhicheng Chen, Dmitrijs Trizna, Qingxiao Xu, Luigino Camastra, Jeff Huang — Texas A&M Univ. + Aisle; arXiv 2605.21824 (20 May 2026, cs.CR/cs.SE). Kod: github.com/OwenSanzas/QuartetFuzz. Sayılar verbatim TEYİTLİ (ilk ~40K; kalan "[özet]").
- **Dört İlke (TEYİTLİ; iki ad düzeltildi):** P1 Mantık Doğruluğu (harness kendi hatasından — bayat durum, sızıntı, yanlış veri — arınık), P2 API Protokol Uyumu (geçerli çağrı sırası/nesne yaşam döngüsü/parametre kısıtı), **P3 Güvenlik Sınırına SAYGI** ("Security Boundary Respect" — iç koda sızmadan public arayüz; önceki "Güvenlik Sınırı" eksikti), **P4 Giriş Noktası Yeterliliği** ("Entry Point Adequacy" — saldırı yüzeyine ilgili, önemli giriş noktası).
- **Fuzzing ÖNCESİ kontrol:** 4 aşama (1 mantık-grubu keşfi, 2 API araştırması, 3 statik-güdümlü derleme, 4 **adversarial validation**). Stage 4 **Adversarial Probing**: reach probe (hedef API'de GDB breakpoint, girdi ulaşıyor mu → HIT/MISS) + run probe (ASan/LSan). **DÜZELTME:** probe'lar SABİT değil — ajan Tablo 8'den koda göre alt-kontrol seçer; harness yalnız seçilen her probe geçerse + tek 600 sn ASan/LSan koşusu + **hem satır hem dal kapsamı > 0 ve giriş fonksiyonu dinamik erişilir** ise gönderilir (artı yumuşak LLM "hazır mı" kontrolü).
- **Bakımcı güveni (50 OSS-Fuzz PROJESİ ile temas — "bakımcı" değil proje):** %58 hiç yanıt vermedi, %24 olumlu, %10 açık ret. Asıl endişe hız/kapsam değil **güven** — eski araçlar sanitizer izi meşru görünen ama kök nedeni harness hatası olan yanlış pozitif seli üretmiş (önceki işlerde FP "%94'e varan" oranlarda).
- **Yanlış pozitif ayıklama:** 4-yollu triaj (harness hatası→derle-düzelt döngüsü / reach kaçırma→derle-düzelt / gerçek kütüphane hatası→yukarı bildir / çökme yok+reach tamam→devam). P1/P2 kontrolleri **58 harness-kaynaklı çökmeyi** rapor olmadan yakaladı (DÜZELTME: 14'ü denetlenen üretim harness'lerinde + 44'ü üretilenlerde). **Dağıtım: %4.8 FP** (42 raporun yalnız 2'si reddedildi), 23 proje, **29 düzeltildi/onaylandı (3 CVE)** — hepsi TEYİTLİ. Ek: 70 projede 586 üretim harness'i denetimi → 53 ihlal (45 onaylı, 35 düzeltildi).
- **5GENT'e doğrudan ders (teyitli kaynakla güçlendi):** [5] doğrulayıcıyı "çökme oldu mu"ya değil **harness-tarafı kontrollere + reach probe'a** göre kapıla; her iddia doğrulanabilir kaynak satırı göstersin; harness hatası ile kütüphane hatasını AÇIKÇA ayır (5GENT'ta eksik — kod incelemesi, bkz. `docs/KOD-INCELEME-2026-11-20.md`); yanlış pozitif oranını ölç ve yayınla; son kararda insanı döngüde tut; kapsamı hedef değil regresyon ölçütü say.

### 8.5 Özgünlük yeniden değerlendirmesi (DÜRÜST — başvuru için kritik)
İki bulgu özgünlük iddiasını daraltıyor: (1) Open5GS ayrıştırıcıları zaten OSS-Fuzz'da harness'li (gece 4); (2) **iFinder, agentik + telekom çekirdeği + Claude keşfini 2026'da zaten yaptı** (81 CVE). Dolayısıyla 5GENT şunları İDDİA ETMEMELİ: "ilk agentik telekom zafiyet bulucu", "5G çekirdeğinde açık bulduk", "agentik orkestrasyon yeni".

5GENT'in **dürüstçe savunulabilir** ayrımı (araştırma-önceliği değil, mühendislik + süreç entegrasyonu):
1. **Fuzzing + otomatik harness üretimi ekseni (DÜZELTİLDİ).** DİKKAT: iFinder'ı "yalnız mantık hatası" diye ayırmak YANLIŞ — iFinder hem bellek hem mantık hatası bulur (§8.2, birincil metin). Teyitli ve dürüst ayrım: **iFinder fuzzing YAPMAZ ve fuzz harness'i ÜRETMEZ** (statik Grep/Glob/Read + LLM muhakemesi + PoC); RANsacked harness'i **elle** yazar ve **tek-mesajlıdır**. 5GENT, kapsam-güdümlü bellek fuzzing'ini **otomatik harness üretimi** ile birleştirir — bu eksende ikisinden de ayrışır.
2. **Çok-mesajlı / stateful bellek fuzzing'i** — RANsacked'in açıkça bıraktığı boşluk; CoreCrisis stateful ama mantık/çökme odaklı ve çok manuel.
3. **Bakımcı-güvenilir triaj** (QuartetFuzz ilkeleri) telekom ön-denetimine taşınmış — yanlış-alarm ayıklama birinci sınıf.
4. **Operatör süreci ürünleşmesi:** NESAS/SCAS tarzı yayın-öncesi güvence kapısı; "araç" değil "kalite kapısı". 
5. **OSS-Fuzz kapsamı DIŞINDAKİ hedefler** (gece 4 bulgusu): OSS-Fuzz'da olmayan NF'ler/derin durumlu yollar.

Konumlama (başvuru taslağı, dürüst — DÜZELTİLMİŞ): *"Mevcut agentik bulucular (iFinder) statik muhakeme + PoC ile çalışıp fuzzing/harness üretmezken, mevcut fuzzer'lar (RANsacked) harness'i elle yazıp tek-mesajlı kalıyor; 5GENT bu ikisinin arasındaki boşluğu — otomatik harness üretimi + çok-mesajlı/stateful bellek-güvenliği fuzzing'i + bakımcı-güvenilir triaj — operatörün yayın-öncesi kalite kapısına oturtuyor."* "Dünyada ilk" denmez; "bildiğimiz kadarıyla bu bileşimde ürünleşmiş bir hat bulamadık" denir. (Eski taslaktaki "iFinder mantık hatalarına bakıyor" ifadesi yanlıştı, kaldırıldı — iFinder bellek hatası da buluyor.)
