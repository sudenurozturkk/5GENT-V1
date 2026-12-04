# 5GENT — 5 Bileşenli Hat İskeleti (`fivegent/hat/`)

Plan §3'teki hattın **en basit çalışan hali**. Amaç: hat MEKANİĞİNİN uçtan uca,
izole ve tekrar üretilebilir biçimde çalıştığını göstermek. **"Yeni açık"
iddiası yoktur**; hedef, bilinen bir CVE sınıfının (CVE-2026-116543) sentetik
örneğidir.

## Bileşenler

| Kutu | Dosya | Durum |
|---|---|---|
| [1] Hedef Hazırlayıcı | `hat.py` (stub) | sentetik hedef seçer; gerçek Open5GS derlemesi ayrı/gözetimli adım |
| [2] Harness Üreten Ajan | `harness_ajani.py` | çözümle → üret → **derle-tamir-döngüsü**. Üretici ŞABLON tabanlı (LLM yuvası işaretli) |
| [3] Fuzzing Motoru | `hat.py` (libFuzzer çağrısı) | `-runs` bütçeli kampanya |
| [4] Çökme Sınıflandırıcı | `siniflandirici.py` | ASan → yapılandırılmış bulgu; stack-hash dedup; `-minimize_crash` |
| [5] Doğrulama/Rapor Ajanı | `dogrulayici.py` | gerçek aday mı / yanlış-alarm mı (SEZGİSEL; LLM yuvası işaretli) |

## Dürüst sınırlar

- **[2] üretici şablon tabanlıdır, LLM çağrısı yoktur.** Bu bir ORKESTRASYON
  iskeletidir; üretim zekâsı (`# >>> LLM YUVASI` ile işaretli yuvalar) henüz
  takılı değildir. Döngü (derle→hata→tamir→yeniden derle) GERÇEKTİR ve testlerle
  doğrulanır.
- **[5] sezgiseldir, kesin hüküm değildir.** Nihai karar bir güvenlik
  mühendisine aittir (sorumlu ifşadan önce).
- **[1] gerçek Open5GS yerine sentetik hedef kullanır.** Gerçek `parse_multipart`
  reprodüksiyonu için `hedefler/open5gs_parse_multipart_harness.c` taslağı +
  ogs kitaplıklarının ASan derlemesi gerekir (bkz. `../CVE-2026-116543-KAYNAK-ANALIZ.md`).

## Çalıştırma

```bash
# Araç zinciri (bu sandbox'ta eksikse):
sudo apt-get update && sudo apt-get install -y libclang-rt-18-dev

cd fivegent/hat
python3 hat.py            # zafiyetli hedef -> çökme beklenir
python3 hat.py --yamali   # yamalı hedef   -> çökme beklenmez (regresyon ayracı)
python3 testler/test_hat.py   # 18 birim testi
```

## Ölçülen koşum (14 Kasım 2026, bu sandbox, clang 18.1.3, 2 çekirdek)

Zafiyetli hedef: çökme saniyeler içinde düştü → `-minimize_crash` ile **9 bayt**
(9 adet `|`: `num_of_part` 0→8, `part[8]`'e OOB) → sınıflandırma
`heap-buffer-overflow, WRITE, 8 bayt, sbi_parca_hedef.c:71` dedup=`f7e785bbe0e9`
→ doğrulama `gercek-acik-adayi`. Yamalı hedef: bütçe doldu, çökme yok, doğrulama
`cokme-yok`. Testler: **18/18 geçti**. (Değerler bu tek koşuma aittir; gerçek NF
hedefinde süre/kapsam farklı olur.)

## Kurallara uyum

Yalnız açık kaynak/sentetik hedef; izole sandbox; gerçek operatör ağına
dokunulmadı; sorumlu ifşa çerçevesi; depo gizli. CLAUDE.md yazım ve yasak-terim
kuralları gözetildi.
