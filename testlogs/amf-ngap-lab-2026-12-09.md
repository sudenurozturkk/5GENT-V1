# AMF NGAP/NAS-5GS durumlu canlı lab — sonuç raporu (8–9 Aralık 2026)

Dal: `gelistirme/amf-ngap-lab`. Ortam: bulut Linux kum havuzu (çekirdek 6.18, 4 çekirdek, 15 GB; `CONFIG_IP_SCTP` yok),
clang 18.1.3, Open5GS `main` @ `57a80503` (8 Aralık 2026), MongoDB 8.0.4 (yalnız 127.0.0.1). Tüm süreçler yerel,
kendi başlattığımız; gerçek ağa dokunulmadı.

## Ne yapıldı
| Parça | Dosya | Not |
|---|---|---|
| Derleme | `fivegent/lab/amf_derle.sh` | AMF + NRF/AUSF/UDM/UDR/PCF/NSSF; ASan + UBSan + kaynak tabanlı kapsam. Kum havuzunda SCTP olmadığı için Open5GS'in gömülü **usrsctp** arka ucu yalnız yerel derlemede Linux'ta seçildi (SCTP, RFC 6951 ile UDP 9899 içinde). NGAP/NAS kodu değişmedi. 4 çekirdekte ~16 dk. |
| SCTP istemci | `sctp_udp.py` | Saf Python asgari SCTP (INIT/COOKIE, DATA/SACK, HEARTBEAT, SHUTDOWN/ABORT), UDP kapsüllemeli; çekirdek SCTP varsa onu kullanır. |
| NGAP | `ngap.py` | pycrate (APER) şablonları: 26 UL iletisi (NG Setup, Initial UE, UL NAS, ICS yanıt/hata, UE Context Release istek/tamam, NG Reset, Error Indication, Handover Required/Cancel/Notify, Path Switch, UE Context Modification, PDU Session Setup/Modify/Release yanıtları, Location Report, RAN Configuration Update/Transfer...). **Kap katmanı**: IE'ler ham bayt; silme/çoğaltma/değer/uzunluk/kritiklik/sıra/sayı mutasyonları. |
| NAS-5GS | `nas5g.py` | IE listesi kodlayıcı (V/LV/LV-E/TV/TV1/TLV/TLV-E) + UE güvenliği: Milenage, TS 33.501 KDF (RES*, KAUSF, KSEAF, KAMF, KNAS), NIA2 (AES-CMAC), NEA2 (AES-CTR). Test vektörleri: TS 35.207 küme 1, TS 33.401 EIA2/EEA2 küme 1. |
| Lab | `amf_lab.py` | NF yöneticisi + gNB/UE istemcisi; durum (AMF-UE-NGAP-ID, RAND/AUTN, anahtarlar, NAS COUNT, GUTI) iletilerden öğrenilir. Kanıt: süreç ölümü + ASan/UBSan/assert raporu ya da yeni dernekte NG Setup'a yanıtsızlık (kilitlenme). Her UL/DL ileti JSON satırına yazılır. |
| Tarama | `amf_tarama.py` | 6 sınıf, 1188 dizi (aşağıda). |
| Kapılar | `amf_kapilar.py` | K1c taze süreçte 2/2; K2c suçlu konum hedef ağaçta + yığında ağ giriş işleyicisi; F yamasız/yamalı farklılık. |
| Kapsam | `amf_kapsam.py` | `kapsam.py` üstünde AMF/NGAP/NAS dosya grupları ve işleyici aileleri. |
| Model | `amf_ajan.py` | İsteğe bağlı; model yalnız bildirimsel JSON dizi önerir, şema doğrulamasından geçmeyen koşulmaz. |
| Kâhin | `amf_kahin.py` | Lab izi → `fivegent/kahin/olay.py` sözleşmesi (NAS alanları, `sonuc` çıkarımı belgede). main'deki `Olay` sınıfıyla 5329 olay doğrulandı. |

Geçerli akış canlı doğrulandı: NG Setup → Registration Request (SUCI, null şema) → Authentication Request →
Authentication Response (RES* AMF'de kabul) → Security Mode Command (NIA2/NEA0) → Security Mode Complete (MAC kabul) →
Initial Context Setup (Registration Accept) → Registration Complete → Configuration Update Command → Deregistration →
UE Context Release.

## Ölçümler
**Kural tabanlı tarama** (8 Aralık 21:17–22:15 UTC = 9 Aralık 00:17–01:15 İstanbul; modelsiz): 1188 dizi, 3463 sn (~2,9 sn/dizi).

| Sınıf | Dizi | İçerik |
|---|---|---|
| durum | 89 | sıra dışı/eksik/yeniden oynatılmış iletiler, kimlik çakışması, iki gNB, SCTP abort/kapatma, NG Reset, MAC bozma, NAS COUNT geri/ileri, güvenlik başlığı türü, 4 UE iç içe, handover/path switch |
| ngap | 388 | geçerli akışın 8 adımının her NGAP IE'sine kap mutasyonları |
| ngap-ek | 410 | kayıtlı UE bağlamında akışta olmayan 15 NGAP iletisine IE mutasyonları |
| nas | 112 | NAS IE mutasyonları (korumalı iletilerde MAC bozuk metin üzerinden yeniden hesaplanır) + kesme |
| ek-ie | 141 | hedef `lib/nas/5gs/message.h`'den okunan, şablonda olmayan isteğe bağlı NAS IE'leri (boş / 1 bayt / en büyük) |
| kes | 48 | NGAP ileti kesme |

Sonuç: **0 yeni çökme / kilitlenme** (aşağıdaki asn1c bulgusu bu koşumda bastırılmıştı; bkz. not).

**Kapsam** (aynı ikili, `llvm-cov`; çöken süreçler profil yazmaz — bu koşumda çökme olmadığı için kayıp yok):

| | Geçerli akış ×3 (taban) | Tarama sonrası |
|---|---|---|
| `src/amf` satır | 5407/24896 (%21) | 9040/24896 (%36) |
| `src/amf` işlev | 171/402 | 242/402 |
| `lib/ngap` satır | 63/355 (%17) | 250/355 (%70) |
| `lib/nas/5gs` satır | 855/14352 (%5) | 2363/14352 (%16) |
| `ngap_handle_*` | 6/27 | 23/27 |
| `gmm_handle_*` | 6/10 | 8/10 |
| `ogs_nas_5gs_decode_*` | 11/199 | 64/199 |

Ulaşılamayan NGAP işleyicileri: `handover_request_ack`, `handover_failure`, `uplink_ran_status_transfer`,
`amf_configuration_update_failure` (handover hazırlığı için PDU oturumu gerekir → SMF+UPF yok; AMF Configuration Update'i
AMF başlatmıyor). GMM: `identity_response` (model koşumu `service_update`'e ulaştı).

**Model destekli koşum** (EVREN, deepseek-v4.1-flash, yoğun saat dışı: 9 Aralık 01:17–01:41 İstanbul). Model, kural
tabanlı taramanın ulaşamadığı işlev listesini görüp JSON dizi önerdi; kod çalıştırmadı.
- Deneme turu (3 tur): 16 dizi koşuldu, 1 tur yanıtı JSON değildi; 0 bulgu.
- Ana tur (12 tur, kapsam ölçümlü): 82 öneri → 76 koşuldu, 4 şema reddi, 2 geçersiz yanıt; **0 bulgu**.
- Kapsam: model dizileri tek başına 315 işleve ulaştı (kural tabanlı 370); kural tabanlının **ulaşmadığı 7 işlev**:
  `gmm_handle_service_update`, `gmm_build_service_accept`, `nas_5gs_send_service_accept`, `gmm_build_status`,
  `nas_5gs_send_gmm_status` ve iki NAS kodlayıcı (Service Request → Service Accept yolu, 5GMM Status). Birleşik: 377 işlev.

`python3 scripts/model_kullanim.py` özeti (iki kayıt birleşik):

| Model | Çağrı (başarılı) | Girdi token | Çıktı token | Harcanan kredi (CR) |
|---|---|---|---|---|
| deepseek-v4.1-flash | 15 (15) | 208905 | 31783 | **0,0796** |

Bütçe sınırı 5 CR idi; harcanan 0,0796 CR. Son görülen kalan kredi: 1019,25 CR.

## Bulgular
### B1 — asn1c APER açık tür çözücüsünde NULL+0 işaretçi aritmetiği (tanımsız davranış; güvenlik açığı DEĞİL)
- Konum: `lib/asn1c/common/aper_opentype.c:43` (`aper_open_type_get_simple`): uzunluğu 0 olan açık türde `buf == NULL`,
  `bufLen == 0` iken `buf + bufLen`. UBSan: `applying zero offset to null pointer`.
- Tetik: kimlik doğrulama gerekmez; SCTP derneği + değeri 0 uzunluklu herhangi bir IE taşıyan NGAP iletisi (ilk görüldüğü:
  NG Setup Request). Yığın: `aper_open_type_get_simple ← ... ← aper_decode ← ogs_asn_decode ← ogs_ngap_decode ← AMF NGAP alımı`.
- Kapılar: K1c taze süreçte 2/2; K2c hedef ağaçta, yığında `ogs_ngap_decode`; F: yamasız derleme 2/2 aynı konumda durur,
  yamalı derleme 2/2 temiz, yamalıda geçerli kayıt akışı çalışıyor.
- Etki değerlendirmesi: bellek okuması/yazması yok; `per_get_many_bits` 0 bit ister. Yalnız UBSan'lı derlemede süreç
  durur. Üretim derlemesinde çökme beklemiyoruz. İlk sınıflandırıcı bunu yanlışlıkla `bellek-guvenligi` etiketledi;
  düzeltildi (`fivegent/hat/siniflandirici.py`, test eklendi).
- Kaynak: dosya Open5GS'in vendored asn1c çalışma zamanı kodu (mouse07410/asn1c çatalı). O depoda aynı satır
  **zaten düzeltilmiş**: `51c9914` (19 Temmuz 2026), `per_get_many_bits(pd, buf ? buf + bufLen : NULL, ...)`. Open5GS'in
  kopyası en son `10477ecdc` (21 Şubat 2023, NGAP v17.3.9) ile güncellenmiş; düzeltmeyi içermiyor. **Yamanın hedefi:
  Open5GS'in vendored asn1c kopyası** (upstream asn1c'den senkron). Yerel yama: `fivegent/lab/yamalar/asn1c-aper-opentype-sifir-uzunluk.patch`.
- Open5GS issue/PR araması (10 sorgu, 9 Aralık): eşleşen kayıt bulamadık (#492 ilgisiz).
- Lab etkisi: bu UB her sıfır uzunluklu IE'de sanitizer'lı AMF'i durdurup arkadaki yolları gizliyordu. Tam tarama, yalnız
  bu dosyada `pointer-overflow` kurtarılabilir derlenip UBSan bastırmasıyla koşuldu (diğer tüm denetimler ölümcül).

### Bulamadıklarımız
1188 kural tabanlı dizi ve model önerili dizilerde AMF'te bellek hatası, assert ya da kilitlenme **bulamadık**. Bu, bu
kapsamda (%36 `src/amf` satırı; PDU oturumu, handover yürütme, N26/SMF yolları kapsam dışı) ölçülen bir sonuçtur;
"hata yok" anlamına gelmez.

## Sınırlar ve açık işler
- SCTP: usrsctp + kendi istemcimiz; çekirdek SCTP'li ortamda (`KernelSctp`) aynı diziler denenmedi.
- SMF/UPF yok: PDU oturumu, handover kaynak hazırlığı, N2 SM iletileri ulaşılamadı. Sonraki adım: mevcut UPF labıyla SMF eklemek.
- `gmm_handle_identity_response`: AMF'in Identity Request göndermesi için SUCI çözülemeyen/GUTI'si bilinmeyen akış gerekir.
- Çöken süreçlerin kapsamı ölçülmez (llvm profili çıkışta yazılır).
- Model koşumu kısa (yalnız deneme ölçeği); kör karşılaştırma yapılmadı.

## Yeniden üretim
```bash
bash fivegent/lab/amf_derle.sh ~/amf-lab            # INSA=build-lab2 ile ikinci derleme
uv pip install -e ".[amf-lab]"
python3 -m fivegent.lab.amf_tarama --insa ~/amf-lab/open5gs/build-lab2 --kaynak ~/amf-lab/open5gs \
   --mongod <mongod> --calisma /tmp/amf-tarama --kapsam-dizini /tmp/amf-tarama/profil --yenile 10
python3 fivegent/lab/amf_kapsam.py --insa ~/amf-lab/open5gs/build-lab2 --kaynak ~/amf-lab/open5gs --profil /tmp/amf-tarama/profil
```
Testler: `fivegent/lab/test_amf_lab.py` (derleme/mongod/pycrate yoksa ilgili kısım ATLANDI yazar).
