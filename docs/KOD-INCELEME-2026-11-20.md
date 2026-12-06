# 5GENT — Kod ve Test İncelemesi (20 Kasım 2026)

Gözetimli tur. `fivegent/hat/` prototipi (hat.py, harness_ajani.py, siniflandirici.py, dogrulayici.py, model_saglayici.py, durum_dizileyici.py) ve test paketi gözden geçirildi; birincil-kaynak doğrulamasıyla (RANsacked/CoreCrisis/iFinder/QuartetFuzz/OSS-Fuzz-Gen) kıyaslandı. Amaç: hatalı, eksik, geliştirilebilir yanları önceliklendirmek. Abartı yok; "hata" ile "iyileştirme" ayrıldı.

Genel değerlendirme: iskelet temiz, dürüst sınırları kod içinde işaretli, testler bileşen düzeyinde sağlam. Aşağıdaki bir madde GERÇEK bir yönlendirme hatası; kalanı literatürle hizalanmış iyileştirmelerdir.

> **UYGULANDI (20 Kasım, aynı tur):** A1 + D1 (çökme tespiti ASan-dışı vakaları da yakalıyor + regresyon testi), B1 + D3 (kütüphane-hatası triaj kolu + testi), ve C2 (max_total_time) işlendi. Testler: 5GENT hat saf-mantık 77 geçti (test_hat 27/0 dahil), regresyon yok. Kalan maddeler (B2 reach probe, C1 refaktör+parite, B3, C3, C5, D2) sonraki tura.

## A. HATALI (düzeltilmeli)

### A1. [YÜKSEK] [✅ DÜZELTİLDİ] hat.py çökme tespiti yalnız ASan'a bakıyor → ASan-dışı çökmeler yanlış yönleniyor
`hat.py:_fuzz_calistir` çökmeyi `"ERROR: AddressSanitizer" in metin` ile belirliyor. Ama libFuzzer'ın yakaladığı çökmelerin bir kısmı ASan hata satırı ÜRETMEZ: `ogs_assert()`/abort → "libFuzzer: deadly signal", ayrıca timeout ve OOM. Bu durumlarda:
- libFuzzer bir çökme artefaktı YAZAR, ama `cokme=False` döner;
- `kos()` bunu "cokme yok (butce doldu)" sayıp YAMALI/temiz yola yönlendirir;
- çökme [4] sınıflandırıcıya ve [5] doğrulayıcıya HİÇ ulaşmaz.

Neden önemli: Open5GS gerçek kodu `ogs_assert()` abort'larıyla DOLU. Yani gerçek hedefte bu yol sık tetiklenir ve orkestratör çökmeyi düşürür. Daha kötüsü: [4]/[5] tam da bu abort/OOM vakalarını "yanlış-alarm" diye ayıklamak için yazıldı (gece-2 hikâyesi) — ama orkestratör onları doğrulayıcıya hiç sokmadığı için projenin övündüğü yanlış-alarm triajı bu vaka için BYPASS ediliyor. Sentetik `sbi_parca_hedef` ASan stack-overflow verdiği için demo bugün çalışıyor; gerçek hedefte açık.

Düzeltme: çökmeyi artefakt varlığı VEYA bilinen libFuzzer işaretleriyle ("deadly signal", "libFuzzer: out-of-memory", "libFuzzer: timeout", "ERROR: AddressSanitizer") tespit et; TÜM çökmeleri [4]→[5]'e yönlendir. Kategori kapısı (dogrulayici `_DIS_KATEGORI`) zaten abort/OOM/timeout'u "olası-yanlış-alarm"a indiriyor — iş sadece onları oraya ulaştırmak. Küçük değişiklik, hikâyeyi GÜÇLENDİRİR.

## B. EKSİK (literatürün işaret ettiği, henüz olmayan)

### B1. [YÜKSEK] [✅ DÜZELTİLDİ] "Gerçek kütüphane hatası → yukarı bildir" kolu yok ([5] dogrulayici)
QuartetFuzz'un (artık TEYİTLİ, §8.4) 4-yollu triajı: harness hatası→düzelt / reach kaçırma→düzelt / **gerçek kütüphane hatası→yukarı bildir** / çökme yok→devam. Bizim `dogrulayici.dogrula` 4. sınıfı (hedef de harness de değil, kitaplık çerçevesi) ayrı ETİKETLEMİYOR; "ne hedefte ne harness'te → elle bak" diyip yapısal puana bırakıyor. Docstring QuartetFuzz'u kaynak gösterdiği için bu kol eksikliği göze çarpıyor. Öneri: `hedef_icinde is False and not harness_icinde` durumunda ayrı "kutuphana-hatasi-adayi (yukari bildir)" etiketi.

### B2. [ORTA] [✅ DÜZELTİLDİ 22 Kasım] Reach probe yok ([5]/[2])
QuartetFuzz'un çekirdek dersi (doğrulandı): Adversarial Probing = girdinin hedef API'ye GERÇEKTEN ulaşıp ulaşmadığının probe'u. Bizim [5] yalnız çökme STACK'inde çerçeve konumu bakıyor; "harness hedefe hiç ulaşmadı" (reach-miss) vakasını ancak çökme olduğunda görebiliyor — çökme yoksa reach körlüğü var. Minimal reach kontrolü (hedef giriş fonksiyonu çökme izinde / kapsamda göründü mü) eklenebilir; literatür bunu açıkça destekliyor, savunulabilir katkı.

### B3. [DÜŞÜK] [✅ DÜZELTİLDİ 22 Kasım] "gercek-acik-adayi" etiketi hedef-teyidi olmadan verilebiliyor
`dogrulayici`: `hedef_isaretleri` boş/None iken (hedef_icinde=None), WRITE(+1)+minimize(+1)=+2 → "gercek-acik-adayi". Yani suçlu çerçeve hedef biriminde TEYİT edilmeden gerçek-aday denebilir. Yumuşak yanlış-pozitif riski. Öneri: "gercek-acik-adayi" için `hedef_icinde is True` şartı; aksi halde en çok "belirsiz".

## C. GELİŞTİRİLEBİLİR (sağlamlık/bakım)

### C1. [ORTA] [✅ DÜZELTİLDİ 22 Kasım] durum_dizileyici: `dizi_simule` çözümleme döngüsünü `tel_coz`'tan kopyalıyor
`dizi_simule` (satır 222–228) tel çözme mantığını `tel_coz` (115–123) ile bağımsız olarak YENİDEN yazıyor. İkisi zamanla ıraksayabilir; kampanyanın doğruluk iddiası `dizi_simule`'nin C `nf_harness.c` kesme kuralıyla birebir eşleşmesine dayanıyor. Öneri: `dizi_simule` çözmeyi `tel_coz`'a devretsin (yalnız durum-makinesi simülasyonu kalsın) + `tel_coz` ile C harness kesme kuralının parite testi.

### C2. [ORTA] [✅ DÜZELTİLDİ] libFuzzer koşumunda duvar-saati sınırı yok
`hat.py` yalnız `-runs=2_000_000`'a dayanıyor; `-max_total_time` yok. Yavaş exec'li gerçek hedefte 2M koşum uzun sürebilir. Sınırlı demo için `-max_total_time=N` (QuartetFuzz'un "tek 600 sn koşu" disiplini gibi) daha güvenli. `-rss_limit_mb` de açıkça ayarlanabilir.

### C3. [DÜŞÜK] [✅ DÜZELTİLDİ 22 Kasım] model_saglayici `_yanittan_kod_cikar` çit-soyma kırılgan
```c fence mantığı (`govde[:2].lower() in ("c\n","c ")` sonra ayrı `startswith("c\n")`) gereksiz/çift ve yalnız `c` dilini işliyor; ```cpp ya da dilsiz ``` bloğunda kaçırabilir. Mevcut test mutlu yolu kapsıyor; sağlamlık iyileştirmesi.

### C4. [DÜŞÜK] hat.py artefakt seçimi ve dedup
`_fuzz_calistir` çok artefakt varsa `arts[0]`'ı keyfî seçiyor. `siniflandirici` stack-hash'i yalnız ilk 3 uygulama çerçevesinin AD'larından üretiyor (Igor uyarısı: stack-hash eksik/fazla sayabilir — belgede zaten not düşülü). Prototip için kabul; bilinir sınır.

### C5. [✅ DÜZELTİLDİ 22 Kasım] fonksiyon_cozumle imza regex'i dar
`(const uint8_t*, size_t)` tam biçimini arıyor; `unsigned char*`, `uint8_t const*` gibi eşdeğerleri kaçırır. Belgede "LLM yuvası bunun dışını karşılar" denince kabul edilebilir; gerçek Open5GS imzalarıyla test edildiğinde genişletilmeli.

## D. TESTLER

Güçlü yanlar: sınıflandırıcı canned-ASan kapsamı iyi; harness_ajani imza-şekli + tamir döngüsü; model_saglayici seam (ağsız); durum kampanyası determinizm + kör-rastgele %0. Derleme-bağımlı adımlar tutarlı ATLANDI.

Eksikler:
- **D1 [YÜKSEK] [✅ DÜZELTİLDİ]:** `hat.kos()` orkestratörünün çökme-YÖNLENDİRME kararı test edilmiyor. A1'i açığa çıkaracak test yok: abort/deadly-signal artefaktı besleyip "hat hâlâ çökmeyi [4]/[5]'e yönlendiriyor mu" assert'i eklenmeli (şu an FAIL eder → A1'i kanıtlar). Saf-mantık test edilebilir (canned metin, derleme gerektirmez).
- **D2 [ORTA] [✅ DÜZELTİLDİ 22 Kasım]:** `tel_coz`/`dizi_simule` çözme ↔ C `nf_harness.c` kesme kuralı parite testi yok (C1 ile bağlı).
- **D3 [DÜŞÜK] [✅ DÜZELTİLDİ]:** dogrulayici'nin "kütüphane çerçevesi → yukarı bildir" vakası test edilmiyor (B1 kolu olmadığı için).

## Öncelik sırası (öneri)
1. A1 + D1 (gerçek hata + kanıt testi) — küçük, yüksek değer, yanlış-alarm hikâyesini sağlamlaştırır.
2. B1 (kütüphane-hatası kolu) + D3 — QuartetFuzz 4-yollu triajı tamamlar.
3. C1 + D2 (dizi_simule refaktör + parite) — divergence tehlikesini kaldırır.
4. B2 (reach probe), C2 (max_total_time) — literatürle hizalı sağlamlık.
5. B3, C3, C5 — düşük öncelik, fırsat buldukça.

Not: Hiçbiri "yeni açık bulduk" iddiası doğurmaz; hepsi mekanik/süreç sağlamlığı. Gerçek Open5GS hedefi + canlı stateful kampanya hâlâ ayrı büyük iş.
