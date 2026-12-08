# 5GENT — kısa özet (sürüm 0.1.0, 8 Aralık 2026)

Bu sayfa projenin **bugünkü** halini anlatır: ne yapar, en güçlü yanları neler, neyi ölçtük, sırada ne var.
Ayrıntı ve ham kayıtlar için [`README.md`](../README.md) ve [`testlogs/`](../testlogs/).

## Bir cümlede
5GENT, açık kaynak 5G çekirdeklerinin (öncelikle Open5GS) ağdan gelen veriyi işleyen kodunda yayın öncesi güvenlik hatası arayan
çok ajanlı bir sistemdir. **"Bulundu" ve "yamalandı" kararını model değil, araç çıktısını kendisi yeniden çalıştıran
deterministik kapılar verir.**

## Neden farklı
| | |
|---|---|
| **Kanıt kapıları** | Her iddia orkestratörce yeniden üretilir (taze süreçte 2/2); çökme hedef kodda mı harness'te mi ayrılır; denetçinin alıntıları dosyada birebir aranır; yama, yamasız/yamalı farklılık testiyle doğrulanır. |
| **Beş çalışma modu** | Geniş tarama, kırmızı takım operasyonu, tekli ajan, yamadan varyant analizi, canlı lab (ASan+UBSan'lı UPF'e karşı PFCP/GTP-U mesaj dizileri). |
| **Modelsiz ve modelli yöntemler birlikte** | Desen kataloğu, kapsam geri bildirimi, aktif otomat öğrenmesi (L#) ve ddmin küçültücü; model yalnız bildirimsel öneri verir, kararı kapılar verir. |
| **Kendi güvenliği** | Model üretimli her kod bubblewrap içinde (ağ yok, temiz ortam, salt okunur kök). Tam yalıtım yoksa **çalışmaz** (fail-closed). 59 denemelik öz denetim takımı. |
| **Model kapısı** | Yalnız https ve izinli ana makineler, yönlendirme yasağı, yanıt şeması ve boyut sınırı; her çağrı için içeriksiz denetim kaydı (model, token, kredi). |
| **Mantık-hatası kâhini** | "Çöktü mü?" yerine "kurala uydu mu?": 3GPP atıflı 13 kural (NAS-5GS, PFCP); ihlal taze süreçte 2/2 yeniden üretilirse kanıt. Düzeltme öncesi Open5GS'te bilinen oturum devralma hatasını 2/2 yakaladı, güncel sürümde yanlış alarm vermedi. |
| **Dürüst ölçüm** | Kör sınavlar koşumdan önce kayda alınır; olumsuz sonuçlar da yazılır. "Bulamadık" ile "yok" ayrılır. |

## Open5GS'e kabul edilen düzeltmeler (3 Aralık 2026)
5GENT'in bulduğu ve kapılarla doğruladığı dört hata için yazılan yamalar, Sudenur Öztürk tarafından Open5GS'e gönderildi ve
ana dala alındı:

| Upstream commit | Issue | Hata | 5GENT'te nasıl bulundu |
|---|---|---|---|
| [`1aa27471`](https://github.com/open5gs/open5gs/commit/1aa27471) | #5233 | `ogs_fqdn_parse` girdi sınırı dışı okuma | geniş tarama + kırmızı takım (iki mod bağımsız) |
| [`28dd8a5c`](https://github.com/open5gs/open5gs/commit/28dd8a5c) | #5234 | PFCP Error Indication Report'ta Remote F-TEID uzunluk denetimi yok | yamadan varyant analizi |
| [`7c77d5bd`](https://github.com/open5gs/open5gs/commit/7c77d5bd) | #5235 | UPF framed-route ağacında işaretli kaydırma taşması (UB) | UBSan kanıt ortamı |
| [`3f8c694d`](https://github.com/open5gs/open5gs/commit/3f8c694d) | #5236 | `ogs_sock_socket` yok edilen sokete erişim (UAF) | hata enjeksiyonu kampanyası |

## Ölçülmüş sonuçlar (bulut Linux kum havuzu)
- **Yukarıdaki düzeltmelerin kanıtı:** `ogs_fqdn_parse` yaması yamasız/yamalı farklılık testinde 19,8 milyon girdide temiz;
  Remote F-TEID okuması gerçek yolda alım tamponu içinde kalıyor (düşük etki, çökme/DoS gözlenmedi).
- **Ajan, hatayı bilmeden gerçek bir hata buldu:** eski sürümde 9+ URR'li oturum silinmesinde dizi taşması (UBSan, taze süreçte
  2/2). Open5GS bunu sonradan, bağımsız olarak düzeltti (30 Ekim 2026).
- **Geriye dönük doğrulama:** düzeltilmiş bir uzaktan DoS (Issue #4699) düzeltme öncesi sürümde yeniden yakalandı.
- **5GENT-Bench (18–21 düzeltilmiş UPF hatası, 28–29 Kasım):** modelsiz temel 2/18, ajan 3/18, desen kataloğu 18/21; otomat
  öğrenmesi ajanların kaçırdığı iki durum hatasını 2/2 buldu. Katalog kıyas görüldükten sonra yazıldığı için bu sayı iyimserdir.
- **Kör sınav v1 (12 hata, ön kayıtlı, 2 Aralık):** kör alt kümede katalog 0/7, ajan 0/7; bir ikincil farklılık ölçüt dışı
  bırakıldı. Bu sonuç kataloğun genellemediğini gösterdi ve v2 tasarımını belirledi.
- **Model sağlayıcıyla uçtan uca (8 Aralık, EVREN, deepseek-v4.1-flash):** model sentetik hedef için harness'i ilk turda
  derlenebilir yazdı; 60 sn fuzz yamasız sürümde ASan taşması buldu. Aynı harness yamalı sürümle derlendi: çökme girdisi yamalıda
  çökmüyor, yamalı sürüm 60 sn'de 86,4 milyon koşumda temiz (Y1+Y2 geçti). Günlük:
  [`testlogs/evren-harness-farklilik-2026-12-08.log`](../testlogs/evren-harness-farklilik-2026-12-08.log).

## Mühendislik durumu (v0.1.0)
- Tek komutla kurulum ve test (`make kur && make test`), kilitli bağımlılıklar, Dockerfile.
- CI: lint, biçim, tip denetimi, testler (tam yalıtım zorunlu), sır taraması (gitleaks), bağımlılık taraması (pip-audit).
- 19 test dosyası, 0 başarısız (9 Aralık 2026).
- Güvenlik politikası, üçüncü taraf lisans bildirimleri, tehdit modeli, platform matrisi.

## Gelecek planı
| Ne zaman | Ne |
|---|---|
| 4 Ocak 2027 | **Kör sınav v2** küme seçimi: yalnız ön kayıttan sonra düzeltilen Open5GS hataları ([ön kayıt](benchmark/ON-KAYIT.md)) |
| 5–10 Ocak 2027 | Dört kol: Open5GS in-tree libFuzzer, modelsiz tarama, kapısız tek model, 5GENT; yanlış alarm oranı dahil |
| 12 Ocak 2027 | Sonuç raporu, olumsuz sonuçlar dahil |
| Sonra | Mantık hataları için kâhin (yanlış yanıt/eşleme), free5GC ve nghttp2'de aynı kapılarla ölçüm, sertifika sabitleme, depo düzeni |

## Sınırlar
- ASan/UBSan yalnız bellek ve tanımsız davranış hatalarını görür; mantık hataları bu kâhinle görünmez.
- Yalnız açık kaynak hedef ve yerel kum havuzu; gerçek operatör ağına dokunulmaz.
- Yalnız Linux; tam yalıtım için bubblewrap gerekir.
