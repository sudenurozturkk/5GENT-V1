# 5GENT Ajan Sistemi (`fivegent/ajan/`)

Kaynak kodu okuyan, hipotez kuran, kanıtı kendisi üreten, kendini denetleyen ve yamayı doğrulayan
çok rollü ajan hattı. Önceki hat (`fivegent/hat/`) "modele bir kez sor → harness al → fuzz et" idi;
bu sistem aynı fuzzer/ASan altyapısını **hakem** olarak kullanır, keşfi ajanlara verir.

**İlke: model hüküm vermez, kanıt üretir.** "Bulundu" ve "yamalandı" kararlarını orkestratör,
modelin iddiasını araç kayıtlarıyla karşılaştırarak verir.

## Akış

```
           ┌────────────┐  hipotezler  ┌────────────┐   iddia: kanitlandi
 işlev ──▶ │   AVCI     │ ───────────▶ │  KANITÇI   │ ──────────────────┐
           │ kod+çağıran│              │ harness,PoC│ ◀── geri bildirim ─┤
           └────────────┘              └────────────┘                    │
                                                         ┌───────────────▼──────────────┐
                                                         │ K1 çökmeyi orkestratör yeniden│
                                                         │    üretir (iddia ≠ kanıt)     │
                                                         │ K2 suçlu çerçeve harness mı?  │
                                                         └───────────────┬──────────────┘
           ┌────────────┐  karar: gercek ┌────────────┐                  │ kanıt (gerekçe değil)
           │  YAMACI    │ ◀───────────── │  DENETÇİ   │ ◀────────────────┘
           │ en küçük   │                │ bağımsız;  │   D1 etki iddiası ASan
           │ yama       │                │ sözleşme   │      erişimiyle tutarlı mı
           └─────┬──────┘                └────────────┘
                 ▼
   Y1 çökme girdisi: YAMASIZ harness çöker, YAMALI harness çökmez (orkestratör derler)
   Y2 yamalı harness 30 sn fuzz: yeni çökme yok
```

| Rol | Araçlar | Bütçe | Çıktı |
|---|---|---|---|
| Avcı | dosya_oku, kod_ara, islev_kaynagi, cagiranlari_bul | 10 adım | hipotez listesi (satır, tür, tetikleyici, çağıran sözleşmesi, güven) |
| Kanıtçı | okuma + harness_derle, harness_calistir, girdi_dene | 14 | kanitlandi / kanitlanamadi / harness_kurulamadi |
| Denetçi | yalnız okuma | 8 | gercek / yanlis-alarm / belirsiz + kök neden, erişilebilirlik, etki |
| Yamacı | okuma + yama_uygula, harness_derle, girdi_dene, harness_calistir | 14 | yama_id + açıklama |

Denetçi kanıtçının akıl yürütmesini **görmez** (onaylama yanlılığı); yalnız harness kaynağını,
ASan özetini, yapısal [5] etiketini ve çökme girdisini görür.

## Kırmızı takım operasyonu (`ekip.py`, `operasyon.py`)

Ajanlar **ortak pano** (blackboard) üzerinden haberleşir. Panodaki her ileti kimlikli (P1, P2…),
yazarı ve türü (senaryo, hipotez, itiraz, destek, zincir, seçim, kanıt) belli; tepkiler hedef iletiye bağlı.

| Tur | Ne olur |
|---|---|
| T0 Keşif | **Lider** giriş noktalarını (NAS, NGAP, PFCP, GTP, SGsAP, SBI) çıkarır, birbirinden farklı senaryolar yazar, her senaryoya 1-2 bakış açısı atar |
| T1 Hipotez | Atanan **uzmanlar** senaryoyu kendi açısından bağımsız inceler: *protokol saldırganı* (alanı uçtan uca izler), *bellek/sınır*, *tamsayı/tip*, *durum/yaşam döngüsü* |
| T2 Çapraz inceleme | Her uzman panoyu okur, diğerlerinin hipotezlerine **itiraz / destek / zincir** ile kaynağa dayalı tepki verir, yeni hipotez ekleyebilir |
| T3 Seçim | Deterministik pano puanı (güven + 0,15·destek + 0,10·zincir − 0,25·itiraz) ve liderin gerekçeli seçimi |
| T4 Kanıt | Seçilenler, ekip tepkileriyle birlikte ortak kanıt hattına girer (kanıtçı → K1 → K2 → denetçi → D1 → yamacı → Y1 → Y2) |
| T5 Geri besleme | Kanıt sonuçları panoya döner; çürüyen hipotezlerin uzmanları ders çıkarıp farklı yol önerir, en güçlüsü bir kez daha kanıta girer |

Uzmanlar farklı modellerle çalıştırılabilir (`--model-uzman-bellek qwen3.8-flash-next` gibi):
bakış çeşitliliğine model çeşitliliği eklenir; denetçi kanıtçıdan farklı modelle bağımsızlaşır.
Kurallar korunur: uzmanın kendi hipotezine tepkisi, var olmayan iletiye tepki ve hipotez olmayan
seçim kodla yok sayılır; "bulundu/yamalandı" kararları yine yalnız deterministik kapılardan çıkar.
Testler: `testler/test_ekip.py` (12).

## Hedef profilleri: Open5GS'e bağlı değil (`profiller/*.json`)

Ajan çekirdeği (roller, pano, kanıt kapıları) hedeften bağımsız. Hedefe özgü her şey profilde:
açıklama, giriş noktaları, okunacak ve hedef dizinler, harness başlıkları, içerme yolları,
bağlanacak kütüphaneler, derleme tarifi. Yama derlemesi hedefin kendi `compile_commands.json`'ını kullanır.

| Profil | Durum |
|---|---|
| `open5gs.json` | çalışıyor (26 Kasım duman testi: profilden derle → çökme → [5] etiketi) |
| `nghttp2.json` | yazıldı, **derlenmedi**: dış depoyu indirme adımı izin denetiminde reddedildi, Sudenur onayı bekleniyor |

Hedef ufku — **telekom yazılım yığını** (operatör tedarik zinciri ön-denetimi):

| Katman | Açık kaynak bileşen | Dil / araç zinciri |
|---|---|---|
| 5G/4G çekirdek | Open5GS, free5GC, OpenAirInterface CN | C / Go / C |
| RAN | srsRAN, OAI RAN | C++ / C |
| SBA (HTTP/2) | nghttp2, libmicrohttpd | C |
| Taşıma | usrsctp (NGAP/S1AP'nin SCTP'si) | C |
| 4G Diameter | freeDiameter | C |
| IMS / VoLTE | Kamailio, Asterisk (SIP) | C |
| 2G/3G | libosmocore, OsmoMSC | C |
| ASN.1 | asn1c üretilmiş kod (NGAP/S1AP) | C |

C/C++ hedefler bugünkü ASan/libFuzzer kanıt hattıyla çalışır; Go için (free5GC) yerleşik fuzz +
yarış denetleyicisiyle ayrı bir kanıt arka ucu gerekir (yapılmadı). Operatörün kapalı kaynak kodu da
aynı profil biçimiyle, kendi sunucusunda ve yerel modelle denetlenebilir (kod dışarı çıkmaz).

## Kanıt ortamları (27 Kasım)

| Profil | Derleme ağacı | Hedef | Kanıt sınıfları |
|---|---|---|---|
| `open5gs.json` | `build_fuzz` (ASan) | `lib/proto`, `lib/core`, `lib/crypt` | bellek güvenliği |
| `open5gs-nf.json` | `build_fuzz` (ASan) | + **ağ fonksiyonlarının kendi kodu**: `src/mme`, `src/amf`, `src/smf`, `src/sgwc`, `src/upf` | bellek güvenliği |
| `open5gs-ubsan.json` | `build_ubsan` (ASan + UBSan) | `open5gs-nf` ile aynı | bellek güvenliği + **tanımsız davranış** |
| `nghttp2.json` | ASan | HTTP/2 / HPACK | bellek güvenliği |
| `free5gc-nas.json` | Go | NAS IE çözücüleri | Go paniği (DoS) |

- **Ağ fonksiyonu kanıt ortamı:** hedef işlev `src/<nf>/` altındaysa harness, o NF'nin statik kütüphanesine (`lib<nf>.a`)
  ve bağımlılıklarına bağlanır. Bağlama listesi ninja'daki çalıştırılabilir dosya bağlama komutundan, içerme/tanım
  bayrakları NF'nin tüm `compile_commands` girdilerinin birleşiminden çıkarılır: elle tarif yok. 5 NF iki ağaçta da
  derlenip çalıştı (MME kodunda 15 sn ≈800 bin girdi). `static` işlevler doğrudan çağrılamaz (çağıranı üzerinden).
- **UBSan:** `build_ubsan` hizalama ve işlev-türü denetimleri kapalı, `-fno-sanitize-recover=undefined` (UB'de durur).
  Sınıflandırıcı `dosya:satır:sütun: runtime error: …` satırından tür ve konumu çıkarır; **sabit dizi sınır dışı ve NULL
  işaretçi UB'si bellek güvenliği**, diğerleri (kaydırma, işaretli taşma, sıfıra bölme…) **tanımsız davranış** sınıfıdır.
  K2 ve T kapıları tanımsız davranışı ayrı kanıt sınıfı olarak kabul eder; denetçi bunu bellek bozulması diye büyütemez.
  Doğrulama: geniş taramanın ASan ile kanıtlayamadığı `ogs_buffer_to_uint64` kaydırma UB'si 9 baytlık girdide
  `ub-shift` (ogs-conv.c:134) olarak yakalandı, 8 baytta yok.
- Testler: `testler/test_kanit_ortami.py` (14; derleme ağaçları yoksa ilgili kısımlar atlanır).

## Gelişmiş yöntemler (27 Kasım): varyant analizi, canlı lab, assert haritası
- **Yamadan varyant analizi** (`varyant.py`): madenci (modelsiz) git geçmişinden güvenlik düzeltmelerini puanlar
  (anahtar sözcük, küçük `.c` farkı, ayrıştırıcı yolu, eklenen koşul). Varyantçı rolü düzeltmenin hata desenini çıkarır ve
  güncel kodda düzeltilmemiş kardeşleri birebir alıntıyla bildirir; yamanın düzelttiği yerin kendisi, alıntısı tutmayan ve
  kapsam dışı adaylar elenir; adaylar `hipotez_kanitla` ile aynı kapılardan geçer. `--devam` ile kesilen koşum sürer.
  Protokol kütüphaneleri (lib/pfcp, lib/gtp, lib/nas, lib/ngap, lib/s1ap, lib/sbi) onları kullanan ağ fonksiyonunun
  bağlantısıyla derlenir (`lib_nf_eslemesi`).
- **Uzaktan DoS kanıt sınıfı:** assert hedef kodda VE yığında profilin ağ giriş işlevlerinden biri varsa K2 "uzaktan-dos"
  olarak geçirir; harness'in iç işlevi doğrudan yanlış çağırmasından doğan assert reddedilir.
- **Canlı lab** (`../lab/`): ASan+UBSan'lı UPF yerel adreste; `pfcp.py` şablon + yapılandırılmış mutasyon (398 IE, ad ile
  yol, QER/URR, Outer Header Creation, ikinci CP eşi); `durumlu_tarama.py` modelsiz 177 dizi; `canli_operasyon.py` durumcu
  rolü (`canli_dizi_dene`) ve kapılar T / K1c (taze süreçte 2/2) / K2c / denetçi + D2; `assert_haritasi.py` N4 giriş
  işleyicisinden çağrı grafiğiyle erişilebilir assertleri aday olarak verir. Eski sürüm denemesi: `--kaynak` (ikiliyle aynı
  sürüm kaynak; kör deneme), `--zaman`.
- Sonuçlar: `../README.md` ve `../../testlogs/canli-lab-2026-11-27.md`, `varyant-open5gs-2026-11-27.md`.

## Geniş tarama: huni + kapsam defteri (`tarama.py`) ve kaynak tipi paketleri (`tipler/`)

Genişlik derinlikten ödün vermeden: **genişlik ucuz katmanda, derinlik pahalı katmanda.**

| Aşama | Ne | Maliyet | Kalite güvencesi |
|---|---|---|---|
| E Envanter | hedef dizinlerdeki tanımlar; imza biçimi, tip paketinden ad ipucu, `static` mi, çağıran sayısı, ağ giriş dizininden çağrılıyor mu | model yok (Open5GS: 301 aday, 7 sn) | deterministik; `ogs_fqdn_parse` modelsiz 2. sırada |
| T Triaj | hızlı model, 5 adım; risk puanı + sınıf + dış veri yolu | düşük | **T-kapısı:** doğrulanmış birebir alıntı yoksa yüksek risk yarıya iner; "emin değilsen derin_inceleme=true" (yanlış negatif pahalıdır) |
| D Derin | yalnız en riskli N işlev; tam zincir, **kapalı döngü** (kanıtlanana ya da hipotezler bitene kadar, önceki çürütmeler kanıtçıya aktarılır) | yüksek | K1, K2, D1, D2, Y1, Y2 |

**Kapsam defteri** (`kapsam.md`) her işlevin hangi aşamaya kadar incelendiğini yazar:
"E: triaj yapılmadı", "T: risk=…", "D: derin incelendi, kanıt yok — bulamadık ≠ yok", "D: DOĞRULANDI".
Geniş tarama "baktık, temiz" diye derinlik iddia edemez.

**Kaynak tipi paketleri** (`tipler/*.json`): `tlv-ikili` (NAS/GTP/PFCP/SGsAP/Diameter), `asn1-per` (NGAP/S1AP),
`http2-sba` (HPACK, çerçeve, JSON, multipart), `sip-metin` (SIP/SDP). Her paket: hata sınıfı **oyun kitabı**
(yalnız genel sınıflar ve kendi doğrulanmış örneklerimiz: `ogs_fqdn_parse`, CVE-2026-116543), her uzmana
tipe özgü **bakış eki**, kanıtçı/yamacıya **harness ipucu**, envantere **ad ipuçları**. Profil `"tipler"` ile seçer;
roller hedefin tipine göre özelleşir. Testler: `testler/test_tarama.py` (13).

## ARTEX karşılaştırmasından gelen geliştirmeler (26 Kasım akşam)

- **Güvenilmez çıktı sınırı:** araç çıktısı her çağrıda rastgele işaretle çevrelenir; kaynaktaki sahte işaret etkisizleştirilir.
- **Ortak hafıza (gerçekler):** `gercek_kaydet` yalnız kaynaktan BİREBİR alıntıyla (satır ±3) kabul eder;
  `gercekleri_listele` ve her rolün görevine eklenen "ekibin doğruladığı gerçekler" tekrar okumayı azaltır.
- **D2 alıntı kapısı:** denetçi kararını birebir kaynak alıntılarına dayandırmak zorunda; tutmayan
  alıntı "gercek" kararını "belirsiz"e düşürür (D1 erişim-türü kapısının genelleşmesi).
- **Token bütçesi:** `--butce-token`; %90'da roller toparlanmaya zorlanır, aşılınca yeni rol/tur başlamaz.
- **Çoklu model, yedeğe geçiş:** `--yedek-model`; düşen model art arda iki kez düşerse sona alınır.
- **Hedef profili:** yukarıda.
Testler: `testler/test_gelistirmeler.py` (19). Toplam: 17 + 12 + 19 + 13 = 61.

## Güvenlik ve kapsam (kodla zorlanır)

- Kum havuzu: dosya yolları kaynak köküne bağlı; kabuk yok; ağ kullanan araç yok; zaman aşımları.
- Yama yalnız kaynak dosyanın **kopyasına** uygulanır ve Open5GS'in kendi derleme bayraklarıyla
  (`compile_commands.json`) ayrı nesneye derlenir; asıl ağaç değişmez.
- Sistem istemi: yalnız açık kaynak kod, istismar geliştirme yok, kanıt = ASan çökmesi.
- Her araç çağrısı `kayit.jsonl`'e yazılır (denetim izi). Model anahtarı hiçbir kayda yazılmaz.
- Çökme girdileri ve harness'ler `--calisma` dizininde kalır; depoya konmaz.

## Çalıştırma

```bash
export FIVEGENT_MODEL_UC=https://model-api.example/v1/chat/completions FIVEGENT_MODEL_AD=glm-5.3
python3 fivegent/ajan/calistir.py --kaynak /tmp/open5gs_fuzz_build/open5gs \
    --insa /tmp/open5gs_fuzz_build/open5gs/build_fuzz --calisma /tmp/ajan1 \
    --islevler ogs_fqdn_parse,ogs_pco_parse [--hipotez 2] [--model-denetci qwen3.8-flash-next]
python3 fivegent/ajan/testler/test_ajan.py     # 17 birim testi, ağ/model gerekmez
```
Çıktılar: `rapor.md`, `durum.json`, `kayit.jsonl`, `kullanim.json`.

## Ölçülen ilk koşum (26 Kasım 2026, bulut sandbox, 2 çekirdek, glm-5.3, düşünme kapalı)

Hedef `ogs_fqdn_parse` (yaması geri alınmış Open5GS `78f1b0a`). Ayrıntı: `testlogs/ajan-2026-11-26.log`.
- Avcı 3 hipotez verdi; en yüksek güvenlisi (yazma taşması) **yanlıştı**.
- Kanıtçı o hipotezi kendi kanıtıyla çürüttü, fuzz ile **asıl hatayı** (girdi sınırı denetimi eksik,
  `types.c:728` okuma taşması) buldu. K1 yeniden üretti, K2 hedef kodda doğruladı.
- Denetçi "gercek" dedi ve elle analizde gözden kaçan bir ağ yüzlü çağıranı buldu
  (`src/mme/sgsap-handler.c:573`, SGsAP VLR adı). Ama etkiyi **abarttı** (okuma taşmasına "yığın
  bozulması" dedi) → D1 kapısı eklendi.
- Yamacı elle yazılan yamayla mantıksal olarak aynı yamayı yazdı; 7 etkisiz yama denemesi yaptı ve
  bütçe bitince Y kapısı yanlış nedenle takıldı → ikisi de düzeltildi.
- Süre 23 dk; ≈450 bin girdi + 15 bin çıktı token; 9 bağlantı hatası (yeniden denemeyle geçti).

## Sınırlar

- Tek işlev, tek koşum: başarı oranı değil, mekanizma kanıtı.
- Y doğrulaması yalnız tek çökme girdisi + 30 sn fuzz; eski/yeni farkı testi (19,8M girdi) bu
  işlev için elle yapıldı, ajanda genel bir fark testi yok.
- Bağlam her adımda büyüyor; uzun koşumda token maliyeti yüksek.
- EVREN'e gönderilen: Open5GS kaynağı (kamuya açık), ASan çıktıları ve harness'ler. Henüz
  bildirilmemiş bulgular bu yoldan modele gider; bu yüzden ajan yalnız seçilmiş açık kaynak
  hedeflerde koşulur, mevcut gizli bulgular ajana verilmez.
