# Durumlu geçiş taraması — ilk tam koşum (14 Aralık 2026)

Ortam: bulut Linux kum havuzu (4 çekirdek, 16 GB). Hedef: Open5GS `main` @ `f83bbcd` (14 Aralık 2026), clang ASan + UBSan,
usrsctp (SCTP-over-UDP). Veritabanı: FerretDB 1.24 (SQLite). Yalnız 127.0.0.x; her lab ayrı ağ ad alanında (`unshare -n`).

## Ne eklendi
- `fivegent/lab/prosedur.py`: kayıt → kimlik doğrulama → güvenlik modu → bağlam kurulumu → PDU oturumu → boşta → kayıt silme
  zincirini 11 durumlu bir modele böler ve her GEÇİŞTE enjeksiyon yapar. Altı sınıf, 1538 dizi:
  `gecis-sira` (durum × ileti matrisi, 663), `gecis-yaris` (çakışan prosedürler, 151), `gecis-pfcp` (SMF'nin N4 yüzü: sahte
  UPF yanıtını bozma/susturma, 98), `gecis-sbi` (komşu NF rolünde SBI isteği, 353), `gecis-zaman` (kısaltılmış NAS
  zamanlayıcılarının dolumu çevresi, 84), `gecis-gecikme` (geçişte konuşulan NF'yi SIGSTOP ile dondurup geç yanıt, 189).
- `fivegent/lab/paralel_tarama.sh`: N lab, N ağ ad alanı. `amf_tarama`: `--parca`, `--devam`, `--bellek-siniri-mb`, `--dizi-dosyasi`.
- Kaynak tüketimi ölçümü: dizi başına AMF yerleşik belleği kayda yazılır; ortamın öldürdüğü süreç (SIGKILL, sanitizer izi yok)
  bulgu sayılmaz.

## Koşum
| Tarama | Dizi | Toplam lab süresi | Paralel lab |
|---|---|---|---|
| klasik (durum, ngap, nas, ek-ie, kes, ngap-ek) | 1188 | 57 dk | 2 |
| geçiş (sira, yaris, pfcp, sbi) | 1265 | 105 dk | 3 |
| geçiş (gecikme) | 189 | 32 dk | 2 |
| geçiş (zaman) | 84 | 10 dk | 1 |

Geçiş haritası (sınıf × durum; dizi sayısı ve gözlenen farklı yanıt türü) `python3 -m fivegent.lab.prosedur --harita <kayıtlar>` ile
üretilir. Her durum en az 9, en çok 68 enjeksiyonla sınandı; kayıtlı/oturumlu durumlarda 17–18 farklı AMF yanıt türü gözlendi.

## Sonuç
- Klasik 1188 dizi: çökme ya da kilitlenme bulamadık. (Bir kayıt, ortamın bellek sınırının süreci öldürmesiydi; aynı dizi
  yalıtılmış koşuda temiz. Bu yanlış alarm sınıfı artık ayrı etiketleniyor.)
- Geçiş taramaları: temiz olmayan sonuçların ayrıntısı sorumlu ifşa tamamlanana kadar bu depoda yayımlanmaz.

## Yan ölçüm: "bellek sızıntısı" sanılan büyüme
Geçerli tek bir kayıt + kayıt silme döngüsü başına AMF belleği ~25 MB büyüyordu (40 döngüde 69 → 1148 MB). ASan yığın profili
büyümenin tek bir ön ayırmadan geldiğini gösterdi: `amf_context_init` içindeki gNB havuzu (`src/amf/context.c:62`, 1,6 GB).
Havuz kullanıldıkça sayfalanıyor; büyüme havuz boyuyla sınırlı, sızıntı değil. `max.peer: 16` ile 30 döngüde 475 MB'ta düzleşti.
Bunu sızıntı diye raporlamadık.

## Sınırlar
- Tek sürüm, tek derleme (sanitizer'lı); usrsctp yolu upstream'in varsayılan lksctp yolundan farklıdır.
- `gecis-sbi` tehdit modeli SBI ağına erişimi varsayar; `gecis-gecikme` NF'yi süreç düzeyinde dondurur (ağ gecikmesi benzetimi).
- Diziler kural tabanlıdır; kapsam geri bildirimi bu koşumda kullanılmadı.
