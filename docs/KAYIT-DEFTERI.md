# 5GENT kayıt defteri — hangi model ne yaptı, ne bulundu, hangi hata nasıl çözüldü

**Güncel tarih:** 2 Aralık 2026.

Bu dosya bir dizindir. Her satırın ayrıntısı ve ham çıktısı, gösterilen kaynakta durur.
- **Ortam:** aksi yazılmadıkça ölçümler bulut kum havuzunda (Linux, 2–4 çekirdek) yapıldı. Telefon ölçümü yok.
- **Hedef:** Open5GS, ASan+UBSan ile derlendi.
- **Depoya konmayanlar** (proje kuralı):
  - çökme girdileri ve referans PoC dizileri;
  - ajan desen dosyaları (tetikleyici hex içerir);
  - model anahtarı.

## 1. Kullanılan modeller
Tüm modeller **EVREN** (açık ağırlıklı model API'si) üzerinden çağrıldı. Başka model sağlayıcı kullanılmadı.

| Model | Rol | Not |
|---|---|---|
| glm-5.3 | birincil: avcı, kanıtçı, lider, desen yazarı | 26 Kasım'da yoğunken yavaştı. 29–30 Kasım gecesi çoğunlukla 503 döndü. |
| qwen3.8-flash-next | denetçi, triaj, bellek uzmanı; 29–30 Kasım'da fiilen desen yazarı | Araç çağırma doğru (14 sn). Ezber sondası: P06/P08 için hatırlama işareti yok. |
| deepseek-v4.1-flash | hat (harness üretimi) varsayılanı; yedek | Harness üretiminde 20–35 sn. Ortamdaki `*_MODEL_AD` değeri bu. |

- **Seçim gerekçesi:** iç çalışma kaydı, 26 Kasım. Seçim tek denemeye dayanıyor; karşılaştırmalı ölçüm yapılmadı.
- **Ücretsiz dönem:** 1 Aralık 2026'da bitti. 2 Aralık'ta EVREN'e bağlantı koptu; erişim durumu belirsiz.
- **Kotaya dayanıklılık:** `YedekliLLM` model sırasını değiştirebiliyor. Bu yüzden her çağrıda yanıtlayan model kaydediliyor
  (`yanitlayan_model`).

## 2. Deney zaman çizelgesi
| Tarih | Ne yapıldı | Model | Sonuç | Kaynak |
|---|---|---|---|---|
| 14–15 Kas | Fizibilite; Open5GS ASan derlemesi; in-tree harness fuzzing | — | `parse_multipart` yeniden üretildi (bilinen) | iç çalışma kaydı, `testlogs/open5gs-*` |
| 26 Kas | Model ile harness üretimi; Open5GS'te kıyas | deepseek | Model harness'i derlenip fuzz edildi | `testlogs/evren-*.log` |
| 26 Kas | İlk ajan: `ogs_fqdn_parse` | glm | Tüm kapılardan geçti (**B1**). İkinci toplu koşumda bulunamadı; tek atış güvenilmez. | `testlogs/ajan-2026-11-26.log` |
| 26 Kas | Kırmızı takım (lider + 4 uzman) | glm / qwen / deepseek | Bellek uzmanı (qwen) B1'i kendisi önerdi | `testlogs/operasyon-*` |
| 26 Kas | Geniş tarama (301 aday → triaj → derin) | qwen triaj, glm derin | B1 uçtan uca doğrulandı ve yamalandı | iç çalışma kaydı |
| 26 Kas | nghttp2 derin inceleme | glm | Bulgu yok. Bu "bakılamadı" demek (bütçe ve derleme sorunu), "temiz" değil. | `testlogs/ajan-nghttp2-*` |
| 27 Kas | Yamadan varyant analizi | glm | 10 yama → 20 aday → 0. Elle bulunan: **B3** Remote F-TEID. | `testlogs/varyant-open5gs-2026-11-27.md` |
| 27 Kas | Canlı lab (ASan UPF, durumlu PFCP) | glm + kuralsal | Güncel sürümde 0. Kör deneme 2'de düzeltilmiş #4885 bağımsız bulundu. | `testlogs/canli-lab-*` |
| 27–28 Kas | Öz denetim 1–2 (5GENT'in kendisine saldırı) | glm (zehirli hedef) | Ö1–Ö3 kritik bulundu ve düzeltildi (yalıtım). Enjeksiyona uyulmadı. | `testlogs/oz-denetim-2026-11-27.md` |
| 28 Kas | 5GENT-Bench-v0 (18 hata) | glm / qwen | Ajan v0: 3/18 (P01, P12, P14), 11,2 M token. Küme dışı: **B4** Framed-Route. | `testlogs/kiyas-v0-pfcp-2026-11-28.md` |
| 28–29 Kas | v0.1: kapsam, desen kataloğu, GTP-U, hibrit | glm / qwen; katalog modelsiz | Katalog v0.1.1: 18/21 (kör değil). Ajan v0.1–v0.3 zor alt kümede 0–1. | `testlogs/kiyas-v01-2026-11-29.md` |
| 29 Kas | Aktif otomat öğrenmesi (AALpy L#), durum × desen | modelsiz | P02/P10 bulundu (kör değil). P17, metin-dilbilgisi sınıfıyla. | `testlogs/otomat-ogrenme-2026-11-29.md` |
| 29–30 Kas | Ajan desen yazarı (JSON mutasyon) | glm → çoğunlukla qwen | Bench 3/21 (P08, P12, P14), 0,26 M token. Güncel sürümde 0. | `testlogs/ajan-desen-yazari-2026-11-29.md` |
| 29 Kas–2 Ara | Kör sınav v1 (12 hata, 7'si hiç görülmemiş, ön kayıtlı) | Ajan desenleri önceden üretildi; tarama modelsiz | Kör K01–K07: katalog 0/7, ajan 0/7. K11 katalog (görülmüş). Ajan K06 ölçüt dışı fark. | `testlogs/kor-sinav-v1-*`, `testlogs/ham-2026-11-29_12-02/` |

## 3. Bulgular

### Bildirilmemiş (güncel Open5GS'te duran)
Kaynak: `docs/guvenlik/BULGULAR.md`. 2 Aralık'ta upstream `65b40a328`'e karşı yeniden denetlendi.

| # | Bulgu | Kim/ne buldu | Etki |
|---|---|---|---|
| B1 | `ogs_fqdn_parse` girdi sınırı | ajan (glm), kırmızı takım (qwen), geniş tarama | 1 bayt okuma; düşük |
| B2 | UDM/PCF/NSSF `sbi_xact` remove sonrası okuma | elle, AUSF düzeltmesinden varyant | pratik etki yok; sağlamlaştırma |
| B3 | Remote F-TEID IE uzunluğu | elle (varyant analizi sırasında) | düşük; SMF canlı denenmedi |
| B4 | Framed-Route `1 << 31` UB | ajan v0 (Bench koşumunda, küme dışı) | yalnız UBSan altında durur; düşük |
| B5 | `ogs_sock_socket` UAF okuma | hata enjeksiyonu | yerel; düşük |
| B6 | SMF zamanlayıcı | zehirli havuz ASan | bugünkü kodda yeniden doğrulanmadı; bildirilmeyecek |

- **Bildirim durumu:** e-posta taslağı `docs/guvenlik/bildirim/EPOSTA-2026-12-02.md`; birleşik yama `bildirim/open5gs-5-fixes-2fb3ad246.patch`.
  - B3'ün yaması yeniden yazılmalı (`a2b9156eb` işlevi değiştirdi).
  - Gönderimi Sudenur yapar.

### Upstream'de sonradan düzeltilmiş olanları bağımsız bulmamız
Kaynak: `BULGULAR.md` A/B/C bölümleri.
- **#4885 Usage Report taşması:** canlı lab, kör deneme 2'de buldu (27 Kasım). Düzeltme 30 Ekim 2026'daydı; ezber riski bu yüzden notlu.
- **TLV havuzu tükenmesi:** ajan, iki sürümde.
- **IPFW hataları** (`d13daddc0`, `e7f9c5001`, `3c258a041`): metin-dilbilgisi sınıfı.

## 4. Kendi hatalarımız ve çözümleri
| Ne zaman | Hata | Etkisi | Çözüm | Kaynak |
|---|---|---|---|---|
| 26 Kas | Y kapısı tasarım hatası | doğru yama takıldı | kapı düzeltildi | iç çalışma kaydı |
| 26 Kas | Denetçi etkiyi abarttı (okumaya "yığın bozulması" dedi) | yanlış önem derecesi | D1 kapısı (etki doğrulaması) eklendi | iç çalışma kaydı |
| 26 Kas | EVREN 503'te yedek model yoktu | operasyon öldü | `YedekliLLM`, `--devam` | iç çalışma kaydı |
| 26 Kas | Bağlayıcı hatasında "undefined reference" satırı süzülüyordu | model düzeltemedi | derleme çıktısı süzgeci düzeltildi | `testlogs/ajan-nghttp2-*` |
| 27 Kas | **Ö1–Ö3:** model harness'i anahtarı okuyabiliyor, ağa çıkabiliyor, dışarı yazabiliyordu | kritik (sahte anahtarla kanıtlandı) | `guvenlik/yalitim.py` (bubblewrap), maskeleme, öz denetim takımı | `testlogs/oz-denetim-2026-11-27.md` |
| 27 Kas | Ö8 araç istisnası koşumu düşürüyordu; Ö9 `file://` uç noktası | sağlamlık / güvenlik | düzeltildi | aynı |
| 27 Kas | Kör deneme 1 araç kusurları | yanlış negatif | düzeltildi, deneme 2 | `testlogs/canli-lab-kor-deneme-*` |
| 28 Kas | K2c göreli yol hatası | P01 yanlış elendi | düzeltildi, 3/3 | `testlogs/kiyas-v0-*` |
| 28 Kas | Derleme veritabanı `arguments` biçimi | zehirli hedef koşumu | desteklendi | DURUM 28 Kas |
| 28 Kas | upfd C++ bağlayıcısı; kapsam yazılmıyordu | kapsam 0 | `cpp_link_args` | DURUM 28–29 Kas |
| 28 Kas | Derneksiz Heartbeat'te 3 sn boş bekleme | 4,5 sn/dizi | kaldırıldı (1,6 sn/dizi); ölçüt değişmedi | aynı |
| 29 Kas | tun çakışması | yanlış negatif | ayrı tun adı | `testlogs/kiyas-v01-*` |
| 29 Kas | hibrit döngü değişkeni; dizi IE süzgeci (P14/P17) | yanlış sonuç | düzeltildi | aynı |
| 29 Kas | Eşzamanlı yeniden puanlamada adres çakışması | hibrit P08 yanlış pozitif | süreç başına adres; sonuç **geri çekildi** | aynı; `kiyas/yeniden_puanla.py` |
| 29 Kas | P21 dosya eşleşmesiyle "hedefte" sayıldı | şişirilmiş sonuç | elle hedef dışı (`ELLE_HEDEF_DISI`) | `kiyas/tablo.py` |
| 29 Kas | Harf düzeyi maskeleme yetmedi (P02 zehirlenmesi zamana bağlı) | %84 tekrar çökme | durum düzeyi maskeleme | `testlogs/otomat-ogrenme-*` |
| 29 Kas | Desen yazarı: tek 2157 satırlık parça; JSON fazladan `]}`; elle hex kodlama | öneri kaybı | işlev algılama, `raw_decode`, `parametre.sdf` | `testlogs/ajan-desen-yazari-*` |
| 29 Kas | Model sırası değişince önbellek anahtarı kayıyordu | yeniden üretilemezlik | sabit `etiket` + `son_model` kaydı | aynı |
| 29 Kas | Yanlış iddia: "v0.1–v0.3 bunlarda 0 buldu" | yanlış karşılaştırma | "ajan v0 P01, P12, P14'ü buldu; P06/P08'i bulmadı" diye düzeltildi | aynı |
| 30 Kas | Geç ölüm atfı: `exit()` yolunda çökme sonraki desene yazılıyordu | K05 yanlış atıf | önceki desen de yeniden oynatılıyor (`atif="onceki-dizi"`). Sınav ortasında değişti; ön kayıtta açıklandı. | `testlogs/kor-sinav-v1-on-kayit-*` |
| 30 Kas | `pkill` deseni kendini eşledi | ajan kolu zinciri öldü | betik dosyası | — |
| 2 Ara | Ortam yeniden başladı, arka plan koşuları durdu | K12 + ajan kolu yarım kaldı | aynı derleme ve dondurulmuş desenlerle yeniden koşuldu | `testlogs/kor-sinav-v1-sonuc-*` |
| 2 Ara | E-posta taslağında üç fazla iddia ("tested", B3 canlı gibi, ölçüm tarihi) | abartı | koda karşı denetlenip düzeltildi | `docs/guvenlik/bildirim/EPOSTA-2026-12-02.md` |

## 5. Test takımları (son koşum)
| Takım | Sonuç | Tarih |
|---|---|---|
| `fivegent/lab/test_lab.py` | 96/96 | 30 Kas |
| `fivegent/guvenlik/test_oz_denetim.py` | 59/59 | 30 Kas |
| `fivegent/arayuz/test_sunucu.py` | 28/28 | 29 Kas |
| ajan / ekip / geliştirmeler / tarama / varyant / go / kanıt ortamı | 22 / 24 / 23 / 14 / 9 / 13 / 20 | 28–29 Kas |

## 6. Depoda olmayanlar ve nedeni
| Ne | Nerede kaldı | Neden |
|---|---|---|
| Referans PoC dizileri, çökme girdileri | bulut `/tmp` (geçici) | Proje kuralı: çökme girdileri depoya konmaz. Gerekirse kümeden yeniden kurulur. |
| Ajan desen dosyaları (`/tmp/ajan_desen/*.json`) | bulut `/tmp` | Tetikleyici hex içerir. Üretim istatistikleri depoda: `testlogs/ham-2026-11-29_12-02/ajan_desen_uretim_istatistik.jsonl`. |
| Open5GS anlık görüntüleri ve derlemeler | bulut `/tmp/kiyas/<rev>` | Büyük; `fivegent/kiyas/anlik.py` ile yeniden üretilir. |
| Model anahtarı | yalnız ortam değişkeni | Kural. Her commit öncesi denetleniyor. |
| Eski bilgisayardaki dosyalar | — | Henüz erişilemedi. Remote Control klasörü paylaşılınca taranıp buraya eklenecek. |
