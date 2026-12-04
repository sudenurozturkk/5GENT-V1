# Aktif otomat öğrenmesi (AALpy) — PFCP/GTP-U UPF, 29 Kasım 2026

Ortam: Claude Code bulut kum havuzu (4 çekirdek, çekirdek SCTP yok, /dev/kvm yok), Open5GS UPF anlık görüntüleri ASan+UBSan.
Kod: `fivegent/ogrenme/` (`pfcp_sul.py` eşleyici, `ogren.py` öğrenme, `kucult.py` ddmin küçültücü + diziye çevirme,
`durum_desen.py` öğrenilmiş durum × desen kataloğu). Algoritma L# (AALpy 2.0.0), eşdeğerlik: rastgele Wp-method (200 test, beklenen
ek uzunluk 5). Model yok, token yok.

## Hız ölçümü
| Ölçüm | Değer |
|---|---|
| UPF başlatma (taze süreç) | medyan 0,5 sn |
| Eski koşturucu, 4 adımlık yaşam döngüsü | taze 1,9 sn; sanal sıfırlama 1,4 sn (sabit beklemeler) |
| Yeni eşleyici, sorgu başına | 0,1–0,6 sn |

## Alfabe (11 soyut girdi)
- ASSOC, REL, HB.
- EST; EST_OHC4 (FAR'a IPv4 GTP-U eşi); EST_OHC6 (bağlanamayan IPv6 eş); EST_RST (PFCPSEReq-Flags RESTI + açık F-TEID).
- MOD; MOD_OHC6 (IPv6 eşe geçiş); DEL; GPDU.

Çıktı: yanıt türü:Cause, COKME (yutucu), YOK.

**Dürüstlük:** alfabe P02 ve P10 bilinerek seçildi; bu iki hatada sonuç kör değil.

## Sonuçlar
| Sürüm | Sıfırlama | Durum / geçiş | Sorgu / adım | Süre | Çökme |
|---|---|---|---|---|---|
| güncel `2fb3ad246` | sanal + 10 sorguda taze | 4 / 44 | 75 / 272 (+202 eşdeğerlik) | 210 sn | yok |
| P02 öncesi `04cfd70fb1` | her sorgu taze | 9 / 99 | 178 / 745 (+267 eşdeğerlik) | 944 sn | `lib/pfcp/context.c:1767` ABRT (`ogs_pfcp_far_f_teid_hash_set`) |
| P10 öncesi `4012f572ed` | her sorgu taze | — | — | — | `context.c:1366` ABRT (`ogs_pfcp_pdr_swap_teid`) ve `context.c:1701` (P02 hatası, bu eski sürümde de var) |

**En kısa çöken kelimeler (soyut):**
- P02: ASSOC, EST_OHC6, EST_OHC6 (aynı bağlanamayan IPv6 eşe ikinci oturum).
- P10: ASSOC, EST_RST.

**Farklılık ölçütü** (kelime 5GENT dizisine çevrildi, `referans.kos`):

| Hata | Düzeltme öncesi | Düzeltme sonrası | Sonuç |
|---|---|---|---|
| P02 | 2/2 çöküyor | 2/2 temiz ("System failure" ile reddediliyor) | **bulundu** |
| P10 | 2/2 çöküyor | 2/2 temiz ("Mandatory IE incorrect") | **bulundu** |

Bu iki hata ajan v0, v0.1, v0.2, hibrit ve v0.3'te bulunamamıştı; desen kataloğu da bulamamıştı.

## Öğrenmenin kendi bulduğu sorunlar (düzeltildi)
1. **Yanıt süzgeci:** oturum yanıtları (51/53/55) tek sayılı türde; "UPF isteği" sanılıp atılıyordu.
2. **Belirsizlik ("ASSOC,EST" → 1 / 64):** sanal sıfırlamada önceki sorguların oturumları UE IP'sini tutuyordu
   ("UE IPv4 ... is owned by another PFCP node"). Sorgu başına tekil UE IP ve TEID verildi; formül kelime uzunluğunu da kapsayacak
   biçimde düzeltildi.
3. **Genel duruma bağlı çökmeler:** eski sürümlerde sanal sıfırlamayla aynı kelime bir kez çöktü, bir kez temiz döndü. Bunun nedeni
   GTP-U eş düğümünün eşler arası paylaşılan genel durum olması. Çözüm:
   - süreç geçmişi kaydediliyor;
   - çökme avında her sorgu taze süreçle koşuyor;
   - `kucult.py` geçmişi ddmin ile küçültüyor.
4. **Adres şeması:** üçüncü sekizli 255'i aşabiliyordu; iki sekizli önek + 62.500 eş olarak değiştirildi.

## Öğrenilmiş durum × desen kataloğu
Her öğrenilmiş durumun en kısa erişim kelimesinden sonra katalogdan tek adımlık bir mutasyon uygulanır (`durum_desen.py`). Kodun bu
ayrımı CoreCrisis'ten geliyor. Gerçek sıfırlama: her 10 sorguda bir taze süreç, çökmeden sonra da taze süreç.

| Sürüm | Durum | Katalog adımı | Deneme | Çöken deneme | Tekil imza | Süre |
|---|---|---|---|---|---|---|
| güncel `2fb3ad246` | 4 | 530 | 2120 | 0 | 0 | 550 sn |
| P17 öncesi `d342458d95` | 9 | 515 | 4120 | 1173 | 7 | 2903 sn |

**P17 öncesi sürümde (`d342458d95`) bulunan 7 imza.** Hepsi kümede bilinen hata. Hepsi düz yaşam döngüsü durumunda (`s1` = ASSOC
sonrası, ya da `s0`) da çıkıyor:
- P02: `context.c:1719`, `ogs_pfcp_far_f_teid_hash_set`, 989 deneme. Bunların 986'sı IPv6 eşli oturumun yarım kaldığı 4
  durumda (s3/s5/s6/s7).
- P06: `types.c:658`, dropped-DL-traffic-threshold.
- P07: `context.c:1434`, `object_teid_hash_set`.
- P08: `types.c:457`, `parse_bitrate`.
- P09: `handler.c:1116`, boş Outer Header Creation.
- P16: `context.c:2043`, `qer_find_or_add`.
- Bilinen UB: `ogs-tlv-msg.c:550`, 149 deneme.

**P17'nin kendisi (`ogs_ipfw_compile_rule`, SDF akış tanımı yalnız "permit") bulunamadı.** Bunun nedeni durum değil, değer:
katalogda tam bu akış tanımı metnini üreten bir desen yok. Durum × desen, kataloğun değer anlam bilgisindeki boşluğu kapatmıyor.
Bu iki eksen bağımsız.

**Katkı ölçüsü (dürüst).** Bu sürümde durum × desen, düz yaşam döngüsüne göre yeni bir imza eklemedi. Maliyeti ise 7,8 kat oldu
(4120 / 530 deneme).

**Verimsizlik.** Çöken denemelerin %84'ü (989 / 1173), "zehirli" durumlarda aynı P02 çökmesinin tekrarıydı: bu durumlarda
şablonun mutasyonsuz hâli zaten çöküyor. Düzeltme `--maskele 1` (varsayılan): her (durum, harf) hücresinde önce tek bir mutasyonsuz
sonda gönderiliyor; sonda çökerse o hücre atlanıyor ve "maskeli" olarak raporlanıyor. Maskeli hücreler kalıntı risk hesabına
girmez, çünkü orada başka bir hata önceki bir hatanın arkasında saklı kalabilir.

**Harf düzeyi maskeleme ölçümü (ikinci P17 koşumu):**
- Sayılar: 3398 deneme, 805 çökme, 28 sonda, 207 deneme atlandı, 2275 sn.
- Sorun: s3/s5/s7'de ASSOC ve GPDU sondaları çöktü, EST sondası geçti; buna karşın EST mutasyonlarının ~190'ı (durum başına)
  yine P02 imzasıyla çöktü. Yarım GTP-U düğümünün etkisi zamana bağlı, harf düzeyi maskeleme yetmiyor.
- Düzeltme: tek bir sonda bile çökerse **durumun tamamı** atlanıyor.

## Değer ekseni: `metin-dilbilgisi` sınıfı (katalog v0.1.2)
- **Ne yapıyor:** dilbilgisiyle ayrıştırılan metin IE'lerini (SDF Filter akış tanımı / IPFW kuralı) sözcük düzeyinde bozuyor.
  İki geçerli örnekten 70 desen üretiyor:
  - önek kısaltmaları;
  - tek sözcük düşürmeleri;
  - sözcük değiştirmeleri (geçersiz önek uzunluğu, ters port aralığı, 256 protokolü vb.);
  - boşluk bozmaları.
- **Dürüstlük:** sınıf P17 bilindikten sonra eklendi; P17'de kör değil.
- **Yöntem:** düz yaşam döngüsü (ASSOC, EST+SDF), `referans.kos`, 29 Kasım, bulut kum havuzu.

| Sürüm | Çöken desen | İmzalar |
|---|---|---|
| P17 öncesi `d342458d95` | 53 / 70 | `ogs-ipfw.c:73` (**P17**, yalnız "permit"), `ogs-ipfw.c:64` (boş akış tanımı), `ipfw2.c` `fill_ip` ub-shift (24), `add_dst` / `add_src` null, `add_proto0` ABRT, `handler.c:580`, `ogs_thread_destroy` |
| P17 sonrası `1c32777659` | 38 / 70 | P17 imzası yok. Geri kalan IPFW imzaları sürüyor (sonraki düzeltmelerin konusu) |
| güncel `2fb3ad246` | **0 / 70** | — |

- **P17 farklılık ölçütü:** "permit" öncesi sürümde 2/2 `ogs-ipfw.c:73` (`ogs_ipfw_compile_rule`) ile çöküyor; sonrasında 2/2 temiz (4 adımın hepsi "Request accepted").
  Sonuç: bulundu (kör değil).
- **Yan ürün:** bu eski sürümde, upstream'de sonradan düzeltilmiş başka IPFW hataları da çıktı. Her düzeltmenin öncesi ve sonrası
  derlendi; 70 desenin hepsi iki sürümde koşuldu. Kaybolan her imza için temsilci girdi öncesinde 2/2 çöktü, sonrasında 2/2 temiz
  döndü.

| Düzeltme | Öncesi çöken | Sonrası çöken | Düzeltmeyle kaybolan imzalar |
|---|---|---|---|
| `d13daddc0` (23 Haziran 2026, boş akış tanımı) | 33 | 32 | `ogs-ipfw.c:64` NULL (boş akış tanımı) |
| `e7f9c5001` (7 Ağustos 2026, geçersiz Flow-Description) | 32 | 8 | `add_src` / `add_dst` NULL ("permit out ip", "permit out ip from" …); `::1/129` → `ogs_thread_destroy` ABRT; `fill_ip` ub-shift'in 16 deseni |
| `3c258a041` (16 Eylül 2026, IPv4 önek / port) | 8 | 0 | `fill_ip` ub-shift'in kalan 8 deseni (port aralıklı `/32` kurallar) |

  - `add_proto0` ABRT ("permit out") ve `handler.c:580`, `1c32777659` ile `456b70dcb0` arasında kayboldu. Düzelten commit
    ayrıca belirlenmedi.
  - Bunlar zaten düzeltilmiş hatalar, bildirim konusu değil. `docs/guvenlik/BULGULAR.md` sicilinde B kategorisinde: kısmen
    bilgili, çünkü sınıf aynı ayrıştırıcıdaki P17 bilinerek yazıldı.

## Kalıntı risk (güncel `2fb3ad246`, 29 Kasım 2026, bulut kum havuzu)
- Soyutlama: L# ile öğrenilen 4 durum, her biri için 530 tek adımlık katalog mutasyonu. Toplam 2120 deneme, 0 çökme.
- Üçün kuralına göre deneme başına çökme olasılığının %95 üst sınırı 3 / 2120 ≈ **%0,14**.
- Bu bir "hata yok" iddiası değildir. Sınır yalnız bu alfabe, bu katalog ve tek adımlık mutasyonlar için geçerlidir.
  Örnek: geçerli Framed-Route ayarlayan bir desen olmadığı için B4'ün yolu bu soyutlamada hiç denenmedi. Buna "bulamadık" denir,
  "yok" denmez.

## Sıradaki
- Kataloğa değer anlam bilgisi eklemek (P17 sınıfı: dilbilgisi tabanlı akış tanımı / SDF metni, sınır değerleri). Ölçüm, maskeleme
  açıkken P17 öncesi sürümde yeniden yapılacak.
- Alfabeden bağımsız kör sınav: bilinen hata kümesinin dışındaki sürümler ve hatalar.
