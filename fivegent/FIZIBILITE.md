# 5GENT — Hafta 1 Fizibilite Notu (araç uygunluğu + hat mekaniği)

**Tarih:** 14 Kasım 2026, gece
**Ortam:** izole bulut sandbox, 2 çekirdek, ~7,8 GB RAM, Ubuntu 24.04 (noble), clang 18.1.3.
**Kapsam kuralı:** yalnız açık kaynak hedef, izole sandbox, gerçek operatör ağına dokunma yok, sorumlu ifşa, depo gizli (proje kuralları).

Bu not iki soruyu yanıtlar: (1) fuzzing araç zinciri bu sandbox'ta kurulabiliyor mu? (2) "derle → fuzz → ASan çökme → küçült → sınıflandır" hattı uçtan uca gerçekten çalışıyor mu?

---

## 1. Araç zinciri uygunluğu (ölçülen, bu ortam/tarih)

| Araç | Başlangıç | Sonuç | Not |
|---|---|---|---|
| clang / clang++ | var (18.1.3) | ✅ | derleyici hazır |
| libFuzzer + ASan runtime | **yoktu** (link hatası) | ✅ kuruldu | `apt-get install libclang-rt-18-dev` (1:18.1.3), standart Ubuntu universe deposundan |
| ASan link testi | — | ✅ | minimal harness derlendi ve koştu ("Done 2 runs") |
| gcc + libasan | var | ✅ | `-fsanitize=address` link oluyor (alternatif sanitizer yolu) |
| AFL++ | yoktu | ⚠️ kurulabilir | apt adayı `4.09c-1ubuntu3`; bu turda KURULMADI, demo libFuzzer ile yapıldı |
| meson | yoktu | ✅ kuruldu | `pip install meson` → 1.12.1 (Open5GS derlemesi için gerekli) |
| ninja | var | ✅ | — |

**Sonuç (fizibilite kapısı 1):** Fuzzing araç zinciri bu sandbox'ta standart depolardan **tamamlanabiliyor**. Başlangıçta libFuzzer/ASan runtime ve AFL++/meson eksikti; libFuzzer/ASan ve meson kuruldu ve doğrulandı, AFL++ hazır ama kurulmadı.

## 2. Hedeflenen bilinen CVE'ler (doğrulama — "bulamadık ≠ yok")

| CVE | Doğrulama | Sınıf / konum | Durum |
|---|---|---|---|
| **CVE-2021-41794** | ✅ gerçek, kamuya açık | Open5GS UPF, PFCP oturum kurulumunda **yığın (stack) tampon taşması**; NCC Group teknik danışmanlığı (6 Ekim 2021), NVD kaydı var | yamalı/kamusal |
| **CVE-2026-116543** | ✅ gerçek, kamuya açık | Open5GS 1.3.0–2.8.0, **SBI multipart ayrıştırıcıda heap OOB write** (`parse_multipart`); VulnCheck/OpenCVE/Debian tracker kayıtları | yamalı/kamusal |

İlgili aile (teyitli, bağlam için): CVE-2026-116544, CVE-2026-2517 (NRF NF-profile ayrıştırıcı taşması), VulDB 324664 (`parse_multipart` NULL deref ≤2.7.5). Her ikisi de **önceden yayımlanmış** açıklardır; 5GENT demo stratejisi bunları sıfırdan yeniden-bulmaktır — "yeni açık bulduk" iddiası yoktur.

## 3. Hat mekaniği kanıtı (uçtan uca, bu turda koşuldu)

Hedef: `demo_parser/` — **sentetik** (kendi yazdığımız) bir uzunluk-alanı ayrıştırıcısı. Open5GS kodu **değildir**; yalnız yukarıdaki iki CVE'nin ortak hata SINIFINI (uzunluk alanına güvenip sınır denetimi yapmamak) örnekler. Gerçek NF koduyla ortak satırı yoktur.

Koşum (`./build_and_run.sh`, 14 Kasım, bu sandbox):

1. **[2] Harness derleme** — `clang -fsanitize=address,fuzzer harness.c tlv_parser.c` → başarılı.
2. **[3] Fuzzing** — libFuzzer saniyeler içinde `heap-buffer-overflow` üretti; girdi **2 bayt**. libFuzzer çıkış kodu 1 (çökme).
3. **[4a] Küçültme** — `-minimize_crash` ile **2 bayt**'a indi (zaten minimal).
4. **[4b] Sınıflandırma** — `classify.py` ASan çıktısını yapılandırdı:
   - hata sınıfı: `heap-buffer-overflow`
   - erişim: `READ`, 10 bayt
   - suçlu çerçeve: `parse_tlv` @ `tlv_parser.c:33:5` (sanitizer interceptor çerçevesi `__asan_memcpy` elendi — ClusterFuzz deseni)
   - stack-hash (dedup): `de5e6197de9a`
   - çıkış kodu 0 (gerçek ASan imzası bulundu)

**Sonuç (fizibilite kapısı 2):** Hattın [2]→[3]→[4] bileşenleri bu sandbox'ta **uçtan uca çalışıyor**. Çökme üretildi, tekrar-üretildi, küçültüldü ve yapılandırılmış bir bulguya çevrildi.

## 4. Bu turda YAPILMAYANLAR / sınırlar (dürüst)

- **Open5GS DERLENMEDİ ve gerçek bir CVE REPRODÜKSE EDİLMEDİ.** Demo sentetik hedeftedir. Open5GS'i ASan ile derleyip gerçek `parse_multipart`/PFCP açığını sandbox'ta yeniden-bulmak bir sonraki (gözetimli) adımdır — meson artık hazır; Open5GS kaynağı + ASan bayrakları + derleme süresi (2 çekirdekte kayda değer) gerekir.
- **UERANSIM kurulmadı** (durumlu protokol tohumlaması için). Fizibilite planının 2. maddesi; ayrı turda.
- **Harness üreten ajan [2] ve doğrulama ajanı [5] otomasyonu yok.** Bu turda harness elle yazıldı (referans); classify.py yalnız [4]'ün prototipi. [5] (yanlış-alarm ayıklama) henüz yer tutucu.
- **AFL++ kurulmadı** (libFuzzer demo için yeterliydi); durumlu/AFLNet mantığı denenmedi.
- Ölçümler bu tek sandbox koşumuna aittir; gerçek NF hedefinde süre/kapsam farklı olacaktır.

## 5. Sıradaki adımlar (öncelik sırası)

1. Open5GS kaynağını izole sandbox'a al, ASan + meson ile derle (gözetimli; derleme süresi ölç).
2. Tek NF ayrıştırıcısını (öncelik: SBI `parse_multipart` — CVE-2026-116543 sınıfı) harness'le; bilinen açığı yeniden-bulmayı dene (reprodüksiyon = garantili demo).
3. Harness üreten ajan iskeleti (OSS-Fuzz-Gen deseni): oku-yaz-derle-düzelt döngüsü.
4. [5] doğrulama/yanlış-alarm ajanı + sorumlu ifşa taslağı şablonu.
5. UERANSIM ile durumlu tohumlama (gerekirse AFLNet mantığı).

> Etik/hukuki çerçeve: tüm çalışma izole sandbox'ta, yalnız açık kaynak hedefte, kamuya açık/yamalı açıklar üzerinde. Gerçek operatör ağına, canlı aboneye, üçüncü taraf üretim sistemine dokunulmaz. Bulgular sorumlu ifşa ile ele alınır. Depo başvuruya (15 Ocak 2027) kadar gizlidir.
