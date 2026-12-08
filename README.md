# 5GENT — 5G çekirdekleri için kanıt üreten yapay zekâ güvenlik ajanları

> **Vitrin deposu.** Bu depo, geliştirme deposunun incelemeye açık kopyası olarak 4 Aralık 2026'da başladı; 8 Aralık 2026'dan beri geliştirme burada sürüyor. Başvuru belgeleri, iç durum notları ve bazı araştırma notları bu kopyada yoktur; metindeki bazı bağlantılar bu yüzden açılmayabilir. Günlük ve kanıt dosyalarındaki mutlak yollar `~/` ile kısaltılmıştır. Tüm hakları Sudenur Öztürk'e aittir; izinsiz kopyalama, kullanım ve türev çalışma yasaktır — bkz. [`LICENSE`](LICENSE).

[![ci](https://github.com/sudenurozturkk/5GENT-V1/actions/workflows/ci.yml/badge.svg)](https://github.com/sudenurozturkk/5GENT-V1/actions/workflows/ci.yml)
**Sürüm 0.1.0** · [Kısa özet](docs/OZET.md) · [Kurulum](docs/KURULUM.md) · [Değişiklikler](CHANGELOG.md) · [Yol haritası](ROADMAP.md) ·
[Güvenlik](SECURITY.md) · [Kör sınav v2 ön kaydı](docs/benchmark/ON-KAYIT.md) · [Üçüncü taraf](THIRD_PARTY_NOTICES.md)

**5GENT** (5G + AGENT), açık kaynak telekom çekirdeklerinin (öncelikle **Open5GS**; ayrıca nghttp2 ve Go ile yazılmış free5GC)
ağdan gelen veriyi işleyen kodunda **yayın öncesi** güvenlik hatası arayan çok ajanlı bir sistemdir. Ajanlar kodu okur, hipotez
kurar, harness ya da canlı mesaj dizisi yazar ve yama önerir. **"Bulundu" ve "yamalandı" kararını model değil, araç çıktısını
kendisi yeniden çalıştıran orkestratör verir.**

Tema: Siber Güvenlik ve Dijital Güven · Odak: Telekomünikasyon · Turkcell Yarının Teknoloji Liderleri 2026–27

![Gösterge paneli](fivegent/arayuz/ekran/gosterge.png)

## Beş çalışma modu

| Mod | Ne yapar | Kanıt |
|---|---|---|
| **Geniş tarama** (`fivegent/ajan/tarama.py`) | Modelsiz envanter → hızlı triaj (birebir alıntı denetimli) → en riskli işlevlere derin inceleme. Kapsam defteri yazar. | ASan / UBSan / Go paniği |
| **Kırmızı takım operasyonu** (`fivegent/ajan/operasyon.py`) | Lider senaryo yazar; protokol, bellek, tamsayı ve durum uzmanları ortak panoda hipotez kurar, itiraz eder, destekler, zincirler. | aynı kanıt hattı |
| **Tekli ajan** (`fivegent/ajan/calistir.py`) | Verilen işlevler için avcı → kanıtçı → denetçi → yamacı kapalı döngüsü. | aynı kanıt hattı |
| **Yamadan varyant analizi** (`fivegent/ajan/varyant.py`) | Git geçmişindeki güvenlik düzeltmelerinden hata desenini çıkarır; güncel kodda düzeltilmemiş **kardeşleri** arar. | aynı kanıt hattı |
| **Canlı lab** (`fivegent/lab/canli_operasyon.py`) | ASan+UBSan'lı ağ fonksiyonunu (UPF, N4/PFCP) yerel adreste çalıştırır; durumcu ajanı **mesaj dizileriyle** durum makinesini dener. Modelsiz assert haritası aday üretir. | süreç ölümü + rapor ya da kilitlenme; taze süreçte 2/2 |

## Kanıt kapıları (deterministik)

| Kapı | Soru |
|---|---|
| **T** | Model "bulamadım" dese de araç kaydında hedef kodda bir çökme var mı? (kayıt esas alınır) |
| **K1 / K1c** | İddia edilen çökme orkestratörce yeniden üretiliyor mu? (canlı labda: aynı dizi taze süreçte 2/2) |
| **K2 / K2c** | Suçlu çerçeve hedef kodda mı, harness'te mi? Assert ise yığında gerçek bir ağ giriş işlevi var mı (→ uzaktan DoS)? |
| **D1** | Bağımsız denetçinin etki iddiası ASan'ın gördüğü erişim türüyle tutarlı mı? |
| **D2** | Denetçinin dayandığı kaynak alıntıları dosyada birebir var mı? Tutmazsa karar "belirsiz"e düşer. |
| **Y1 / Y2** | Çökme girdisi yamasızda çöker, yamalıda çökmez mi? Yamalı sürüm kısa fuzz'da yeni çökme veriyor mu? |

Denetçi, kanıtçının akıl yürütmesini görmez (onaylama yanlılığını kırmak için). Araç çıktıları rastgele işaretli
"güvenilmez veri" sınırı içinde verilir.

## 5GENT'in kendi güvenliği (öz denetim)

5GENT modelin yazdığı kodu derleyip çalıştırır, model de güvenilmez hedef kodu okur. Bu yüzden 5GENT kendi tehdit modeline
([`docs/guvenlik/TEHDIT-MODELI.md`](docs/guvenlik/TEHDIT-MODELI.md)) ve gerçek saldırı denemeleri yapan bir öz denetim takımına
(`fivegent/guvenlik/test_oz_denetim.py`, 49 deneme) sahiptir.

27 Kasım 2026 denetiminde yalıtım öncesi durum sahte anahtarla ölçüldü: modelin yazabileceği bir harness anahtarı okuyabiliyor,
dış ağa bağlanabiliyor ve kum havuzu dışına yazabiliyordu. Şimdi modelin ürettiği her kod (harness, yama, Go fuzz testi) ve
derleyicisi **bubblewrap** içinde çalışır:
- temiz ortam, ağ yok, kök dosya sistemi salt okunur, yalnız çalışma dizini yazılabilir;
- süreçler ayrı;
- ikili özeti ile kapı bütünlüğü denetimi;
- çıktılarda gizli değer maskeleme.

## Arayüz

Yalnız Python standart kütüphanesi ve tek sayfa; dış CDN yok. Ayrıntı: [`fivegent/arayuz/README.md`](fivegent/arayuz/README.md).

```bash
python3 fivegent/arayuz/sunucu.py --port 8790 --kok /tmp     # terminaldeki erişim anahtarıyla giriş
```

| | |
|---|---|
| ![Koşumlar](fivegent/arayuz/ekran/kosumlar.png) **Koşumlar** — tür ve durum süzgeci, canlı durum noktası | ![Yeni koşum](fivegent/arayuz/ekran/yeni_kosum.png) **Yeni koşum** — beş mod, hedef profili, rol başına model, token bütçesi |
| ![Bulgular](fivegent/arayuz/ekran/bulgular.png) **Bulgular** — her hipotezin kanıt zinciri, bağımsız denetçi, alıntılar, harness, yama farkı | ![Ekip panosu](fivegent/arayuz/ekran/pano.png) **Ekip panosu** — senaryo, hipotez, itiraz, destek, zincir |
| ![Varyant defteri](fivegent/arayuz/ekran/varyant.png) **Varyant defteri** — yama → desen → düzeltilmemiş kardeş adayları → kanıt | ![Canlı lab](fivegent/arayuz/ekran/canli_lab.png) **Canlı lab** — odaklar, denenen diziler, kapsama defteri |
| ![Assert haritası](fivegent/arayuz/ekran/assert_haritasi.png) **Assert haritası** — N4 giriş işleyicisinden erişilebilir assertler (modelsiz) | ![Kapsam defteri](fivegent/arayuz/ekran/kapsam.png) **Kapsam defteri** — huni ve her işlevin incelendiği derinlik ("bulamadık ≠ yok") |
| ![Hedefler](fivegent/arayuz/ekran/profiller.png) **Hedefler ve tipler** — profiller (C/Go), kaynak tipi paketleri | ![Nasıl çalışır](fivegent/arayuz/ekran/nasil_calisir.png) **Nasıl çalışır** |
| ![Kıyas](fivegent/arayuz/ekran/kiyas.png) **Kıyas (Bench)** — düzeltilmiş hatalarda yöntem × hata bulma tablosu (PoC'siz), dürüstlük notları | |

Ekran görüntüleri 27 Kasım 2026'da bu depodaki gerçek koşum verileriyle alındı (bulut kum havuzu).

## Open5GS'e kabul edilen düzeltmeler (3 Aralık 2026)
5GENT'in bulduğu ve kapılarla doğruladığı dört hata için yazılan yamalar, Sudenur Öztürk tarafından Open5GS'e gönderildi ve
ana dala alındı:

| Upstream commit | Issue | Hata | 5GENT'te nasıl bulundu |
|---|---|---|---|
| [`1aa27471`](https://github.com/open5gs/open5gs/commit/1aa27471) | #5233 | `ogs_fqdn_parse` girdi sınırı dışı okuma | geniş tarama + kırmızı takım (iki mod bağımsız) |
| [`28dd8a5c`](https://github.com/open5gs/open5gs/commit/28dd8a5c) | #5234 | PFCP Error Indication Report'ta Remote F-TEID uzunluk denetimi yok | yamadan varyant analizi |
| [`7c77d5bd`](https://github.com/open5gs/open5gs/commit/7c77d5bd) | #5235 | UPF framed-route ağacında işaretli kaydırma taşması (UB) | UBSan kanıt ortamı |
| [`3f8c694d`](https://github.com/open5gs/open5gs/commit/3f8c694d) | #5236 | `ogs_sock_socket` yok edilen sokete erişim (UAF) | hata enjeksiyonu kampanyası |

## Ölçülen sonuçlar (bulut kum havuzu, 26–27 Kasım 2026)

Ayrıntılar ve ham günlükler [`testlogs/`](testlogs/) altında. Teyitsiz iddia yazılmaz; "bulamadık" ile "yok" ayrılır.

- **`ogs_fqdn_parse` girdi sınırı okuma taşması** (Open5GS `lib/proto/types.c:722/728`): geniş tarama ve kırmızı takım
  operasyonu ayrı ayrı buldu, tüm kapılar geçti; yerel yama farklılık testiyle (19,8 milyon girdi) doğrulandı.
  Yama: `fivegent/hat/hedefler/open5gs_yama/ogs_fqdn_parse-giris-siniri.patch`.
- **`ogs_buffer_to_uint64` kaydırma UB'si** (`lib/core/ogs-conv.c:134`, 9 baytlık girdi): UBSan kanıt ortamı yakalıyor.
- **Varyant analizi:** 10 güvenlik yaması → 20 kardeş adayı → 5 kanıt denemesi → 0 kanıt. Elle sınanan bir kardeş:
  `ogs_pfcp_far_find_by_pfcp_session_report` Remote F-TEID'i IE uzunluğunu denetlemeden okuyor (düzeltilen F-SEID/F-TEID
  deseniyle aynı sınıf). Harness'te ASan okuma taşması; yerel yama 60 sn fuzz'da yaklaşık 20,6 milyon koşumda temiz. Gerçek yolda
  okuma alım tamponunun içinde kalıyor: **düşük etki**; çökme ya da DoS gözlenmedi.
  Yama: `fivegent/hat/hedefler/open5gs_yama/ogs_pfcp_far_find_by_pfcp_session_report-remote-f-teid-uzunlugu.patch`.
- **Canlı lab (güncel UPF):** 31 ajan dizisi + 348 kural tabanlı dizi + assert odağında 7 dizi; çökme ya da kilitlenme
  bulamadık. İkinci bir CP eşinin başkasının oturumunu değiştirip silemediği ölçüldü.
- **Geriye dönük doğrulama:** lab, Open5GS'te düzeltilmiş bir uzaktan DoS'u (028e1dbb5, Issue #4699) düzeltme öncesi
  sürümde yeniden yakaladı: `ogs_fatal("Unknown family")`, yığında N4 giriş işleyicisi, taze süreçte 2/2. Tetikleyiciyi
  commit mesajından biz seçtik. Ajanın hatayı bilmeden yaptığı ilk kör deneme bulamadı. Nedenleri araçtaydı (yanlış IE yolu,
  derneksiz diziler) ve düzeltildi. **İkinci kör denemede ajan, hatayı bilmeden başka bir gerçek hatayı buldu:** eski sürümde
  9+ URR'li oturumun silinmesi `ogs_pfcp_build_session_deletion_response`'ta 8 elemanlı Usage Report dizisini taşırıyor
  (UBSan, `lib/pfcp/build.c:1091`; taze süreçte 2/2; denetçi + alıntı 8/8). Open5GS bunu sonradan düzeltmiş (5282c8d8f,
  30 Ekim 2026, Issue #4885); güncel sürüm temiz.
- **Yanlış alarm ayıklama:** nghttp2'de harness'in API'yi yanlış kullanmasından doğan sahte "bulgu" `-Werror` tür
  bayraklarıyla, olumsuz cümleye takılan etki uyarısı yapılandırılmış `etki_erisim` alanıyla giderildi.

## Ölçülen bulma oranı: 5GENT-Bench-v0 (28 Kasım 2026)
Open5GS UPF/PFCP'de **18 düzeltilmiş hata**: her biri lab dizisinden kurulmuş bir referans PoC ile doğrulandı (düzeltme öncesinde çöker,
sonrasında çökmez).

Ajan düzeltme öncesi sürümün (`.git`'siz) kaynağını okuyup canlı UPF'e karşı çalıştı. Yalnız dosya adı ipucu verildi; açık ağırlıklı
model, tek tekrar kullanıldı.

- **3 / 18 hata bulundu.** Düzeltme öncesinde çöken, sonrasında çökmeyen dizi; kapılarla doğrulandı.
- **Küme dışında 2 gerçek hata daha bulundu:**
  - biri Open5GS'te sonradan düzeltilmiş bir uzaktan DoS;
  - biri o tarihte güncel kodda duran, düşük etkili bir tanımsız davranış (Framed-Route ağacı); yaması 3 Aralık 2026'da
    upstream'e alındı (`7c77d5bd`).
- **Ezber sondası:** modelin bu düzeltmeleri hatırladığına dair iz bulunamadı.

Ayrıntı, sınırlar ve dürüst karşılaştırma notu: [`testlogs/kiyas-v0-pfcp-2026-11-28.md`](testlogs/kiyas-v0-pfcp-2026-11-28.md).

## 5GENT-Bench v0.1 sonuçları (28–29 Kasım 2026, bulut kum havuzu)
Aynı ölçüt: düzeltme öncesinde çöken, sonrasında çökmeyen dizi, çökme hedef dosyada. Her "bulundu" ayrıca teyit edildi
(düzeltme sonrası 2 ek tekrar).

| Yöntem | Bulunan | Model |
|---|---|---|
| Modelsiz temel tarama | 2 / 18 | — |
| Ajan v0 (dosya ipucu) | 3 / 18 | 11,2 M token |
| Desen kataloğu v0.1.1 (modelsiz) | **18 / 21** | — |
| Ajan v0.1 / v0.2 (kapsam, desen_tara), zor alt küme | 0 / 8 · 1 / 9 | 3,6 M · 5,9 M |
| Hibrit / v0.3, kataloğun kaçırdıkları | 0 / 3 · 0 / 2 | 1,2 M · 1,5 M |
| **Ajan desen yazarı (v0.2, ipucusuz, 29 Kasım)** | **3 / 21** hedef hata (P08, P12, P14) | 0,26 M |

**Dürüst okuma:**
- Kümedeki hataların çoğu alan bozulması. Hedef sürümün IE ağacına tekdüze uygulanan modelsiz katalog açık ara en iyisi.
- Ancak katalog sınıfları kıyas görüldükten sonra yazıldı; bu bir genelleme kanıtı değil. Katalog donduruldu; kör ölçüm sonraki iş.
- Durum bağımlı hatalarda (P02, P10) ajan bu gece başarılı olamadı.
- Ayrıntı, hata ayıklama kaydı ve yanlış pozitifin geri çekilmesi: [`testlogs/kiyas-v01-2026-11-29.md`](testlogs/kiyas-v01-2026-11-29.md).
  Arayüzde **Kıyas** sayfası.

## v0.1: canlı labın yeni yetenekleri (28–29 Kasım 2026)
Bench-v0'ın ortaya çıkardığı eksiklere karşı:

| Yetenek | Ne yapar |
|---|---|
| **Kapsam geri bildirimi** (`lab/kapsam.py`) | UPF kapsam ölçümüyle derlenir; ajan her denemenin hangi işlevleri **ilk kez** çalıştırdığını görür. `kapsam_raporu`, incelenen dosyalarda hiç çalışmamış işlevleri ve dalları listeler. |
| **Desen kataloğu** (`lab/desenler.py`, modelsiz) | iFinder hata sınıfları (eksik/bozuk alan, sınır dışı ya da tanımsız kimlik, sayı sınırı, numaralandırma, DNS etiketi). Hedef sürümün kendi IE ağacına (message.c) ve yalnız kodun gerçekten okuduğu IE'lere tekdüze uygulanır. |
| **GTP-U gönderimi** (`lab/gtpu.py`) | Kullanıcı düzlemi (N3): G-PDU, Echo, Error Indication. Hedef TEID kurulum yanıtından alınır. Bench'e lab'ın önceden erişemediği 2 hata eklendi. |
| **Hibrit kip** (`kiyas/kosu.py --hibrit`) | Önce modelsiz katalog, sonra ajan. Ajan, kataloğun ulaşamadığı dallara yönlendirilir. |
| **Ajan** | Bağlam sıkıştırma, okuma/deneme dengesi uyarısı, denetçi oylaması (3 bağımsız çağrı, çoğunluk). |

Kataloğun Bench-v0 sonuçları görüldükten sonra yazıldığı not edildi. Bu yüzden onun kıyas sonucu iyimser okunmalıdır.

## v0.2: aktif otomat öğrenmesi ve ajan desen yazarı (29 Kasım 2026)
| Yetenek | Ne yapar |
|---|---|
| **Otomat öğrenmesi** (`ogrenme/pfcp_sul.py`, `ogren.py`) | AALpy L# ile UPF'in PFCP/GTP-U Mealy modelini canlı süreçten öğrenir: 11 soyut girdi, gerçek sıfırlama (sorgu başına taze süreç). Çökme geçişleri bulgu adayıdır. |
| **Küçültücü** (`ogrenme/kucult.py`) | Çöken kelimeyi süreç geçmişiyle ddmin'den geçirir, 5GENT dizisine çevirir; farklılık ölçütüyle sınanır. |
| **Durum × desen** (`ogrenme/durum_desen.py`) | Katalog mutasyonlarını öğrenilen her durumda uygular (CoreCrisis ayrımı). Zehirli durumlar maskelenir. Kalıntı risk ifadesi üretir. |
| **Değer ekseni** (`lab/desenler.py` `metin-dilbilgisi`) | Dilbilgisiyle ayrıştırılan metin IE'lerinde (SDF akış tanımı) sözcük düzeyinde kısaltma, düşürme ve değiştirme. |
| **Ajan desen yazarı** (`ogrenme/desen_yazari.py`) | Model düzeltme öncesi sürümün kaynak kodunu işlev hizalı parçalarla okur, yalnız **bildirimsel** mutasyon önerir (JSON). Model kodu çalışmaz; öneriler beyaz liste ve 5GENT kodlayıcısından geçer, kararı kapılar verir. |

**Ölçülenler** (bulut kum havuzu, ASan+UBSan, 29 Kasım):
- Otomat öğrenmesi P02 ve P10'u (ajanların kaçırdığı iki durum hatası) farklılık ölçütüyle 2/2 buldu. Alfabe bu hatalar bilinerek
  seçildi: kör değil.
- Durum × desen, P17'yi kapatmadı; eksik olan değer bilgisiydi. `metin-dilbilgisi` P17'yi 2/2 buldu (kör değil). Eski sürümlerde
  upstream'in sonradan düzelttiği 4 IPFW hatasını da çıkardı; her biri düzelten commit'le 2/2 eşleşti.
- Güncel sürümde: 4 durum × 530 mutasyon = 2120 deneme, 0 çökme. Bu soyutlamada deneme başına %95 üst sınır ≈ %0,14. Bu "hata
  yok" demek değildir.
- Kör sınav v1 (12 düzeltilmiş UPF hatası, koşumdan önce kayda alındı): dondurulmuş katalog ve ajan desen yazarı kolları
  koşuyor. Ayrıntı: [`testlogs/otomat-ogrenme-2026-11-29.md`](testlogs/otomat-ogrenme-2026-11-29.md),
  [`testlogs/kor-sinav-v1-on-kayit-2026-11-29.md`](testlogs/kor-sinav-v1-on-kayit-2026-11-29.md).

## Yerleşim

```
fivegent/
  ajan/        roller, orkestratör ve kapılar, araç kutusu (kum havuzu), tarama, operasyon, varyant, Go arka ucu,
               hedef profilleri (profiller/), kaynak tipi paketleri (tipler/), testler (testler/)
  kiyas/       5GENT-Bench: anlık görüntü kurucu, referans PoC doğrulayıcı, kör koşturucu, ezber sondası, kapı yeniden değerlendirme
  guvenlik/    yalıtılmış yürütme (bubblewrap), gizli değer maskeleme, öz denetim takımı
  lab/         PFCP kodlayıcı (pfcp.py, 398 IE tablosu), GTP-U (gtpu.py), canlı NF yöneticisi (nf.py), kural tabanlı
               durumlu tarama, desen kataloğu (desenler.py), kapsam geri bildirimi (kapsam.py), assert haritası,
               durumcu ajanı ve canlı kapılar (canli_operasyon.py), test_lab.py
  arayuz/      web arayüzü (sunucu.py, statik/), ekran görüntüleri (ekran/), test_sunucu.py
  ogrenme/     aktif otomat öğrenmesi (AALpy eşleyici, L#), ddmin küçültücü, durum × desen, ajan desen yazarı
  hat/         sınıflandırıcı (ASan/UBSan/assert/Go), model sağlayıcı, hedef yamaları (hedefler/open5gs_yama/)
  FIZIBILITE.md, demo_parser/, classify.py, build_and_run.sh   — Hafta 1 fizibilite çıktısı (tarihsel)
```

## Kurulum ve testler

Kurulum, Docker ile tek komutlu çalıştırma, yalıtım politikası ve desteklenen platformlar: [`docs/KURULUM.md`](docs/KURULUM.md).
Yalnız Linux; tam yalıtım (bubblewrap) yoksa model üretimli kod çalıştırılmaz.

```bash
make kur && make test      # tüm test dosyalarını koşar; özet: "N dosya, 0 başarısız"
make denetim               # lint + tip denetimi + testler (CI ile aynı)
```

Tek tek:

```bash
python3 fivegent/ajan/testler/test_ajan.py           # 22  kum havuzu, rol döngüsü, kapılar
python3 fivegent/ajan/testler/test_ekip.py           # 24  kırmızı takım panosu ve seçim
python3 fivegent/ajan/testler/test_gelistirmeler.py  # 23
python3 fivegent/ajan/testler/test_tarama.py         # 14  huni ve kapsam defteri
python3 fivegent/ajan/testler/test_varyant.py        #  9  madenci ve varyant akışı
python3 fivegent/ajan/testler/test_go.py             # 13  Go arka ucu
python3 fivegent/ajan/testler/test_kanit_ortami.py   # 20  UBSan, NF bağlama, protokol kütüphanesi yaması (derleme ağacı gerekir)
python3 fivegent/lab/test_lab.py                     # 96  PFCP, GTP-U, desenler, kapsam, oylama, canlı kapılar, gerçek UPF, otomat
python3 fivegent/arayuz/test_sunucu.py               # 28  oturum, CSP, dosya erişimi, yeni koşum türleri
python3 fivegent/guvenlik/test_oz_denetim.py         # 59  öz denetim: 5GENT'e karşı saldırı denemeleri (S14: desen yazarı)
```

Gerçek derleme ağacı ya da UPF ikilisi yoksa ilgili testler **atlandığını yazarak** atlanır.

## Etik ve kapsam (bağlayıcı)
- Yalnız **açık kaynak** hedef ve kum havuzu. Gerçek operatör ağına, canlı aboneye ya da üçüncü taraf sisteme dokunulmaz;
  canlı lab yalnız 127.0.0.x üzerinde kendi başlattığımız süreçle çalışır.
- Kum havuzu kodla zorlanır: kaynak kökü dışına yol yok, kabuk yok, yama yalnız kopyada.
- Çökme girdileri depoya konmaz; arayüz de sunmaz.
- Model anahtarı yalnız ortam değişkeninden okunur; dosyaya ve günlüğe yazılmaz.
- Bulgular sorumlu ifşa ile ele alınır; upstream'e bildirim ekip kararıdır.
- Bu depo bir vitrin kopyasıdır; tüm hakları Sudenur Öztürk'e aittir (bkz. `LICENSE`). Open5GS alıntıları kendi lisansına (AGPL-3.0) tabidir.
