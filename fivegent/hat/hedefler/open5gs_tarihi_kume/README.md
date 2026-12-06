# 5GENT — Tarihi hata kümesiyle ölçüm (26 Kasım 2026)

**Soru:** 5GENT, Open5GS'te geçmişte bulunup düzeltilmiş gerçek hataları
yeniden bulabiliyor mu? Düz (upstream) fuzzing'e göre ne katıyor?

**Ortam:** izole bulut sandbox, 2 çekirdek. Taban ağaç: upstream main
`561e1af43` (2026-11-25), ASan + libFuzzer, **havuz zehirlemesi yok**
(düz upstream = taban çizgisi). Kaynak: Open5GS tam git geçmişi.

Kural: çökme girdileri depoya konmaz, yalnız sonuç bilgisi kaydedilir.
CVE-2026-116543 (`6820c2743`) ve aynı multipart ayrıştırıcı bölgesindeki
düzeltmeler bilinçli olarak küme dışında tutuldu.

## 1. Ayrıştırıcı hataları — fuzzing (Magma tarzı geri ekleme)

Yöntem: düzeltme commit'i güncel main'e TERS uygulanır, hatalı fonksiyona
doğrudan ulaşan upstream harness yeniden derlenir, **boş korpusla** (tohum
yanlılığı olmasın) 2 süreç × 8 dk koşulur. "Bulundu" = çökme konumu ya da
yığını geri alınan dosya/fonksiyonda (5GENT sınıflandırıcısıyla). Kontrol:
aynı harness'ler dokunulmamış main'de 2,5–3 dk koşuldu → 0 çökme.

| Düzeltme | Alan | Taban fuzzing | + 5GENT kuyruk zehirleme |
|---|---|---|---|
| `93b24ec21` (2026-05) | PFCP paket eşleme sınırları | **bulundu, 5 sn** (heap-buffer-overflow) | — |
| `370647958` (2025-05) | ipfw kural ayrıştırma | **bulundu, 15 sn** (stack-buffer-overflow) | — |
| `1c3277765` (2025-11) | ipfw hata işleme | **bulundu, 5 sn** (SEGV) | — |
| `f7ec6ea2e` (2026-03) | GTP IE uzunlukları | **bulundu, 170 sn** (erişilebilir assert) | — |
| `663e51044` (2026-08) | NAS QoS kuralları | bulunamadı (8 dk) | **bulundu, 40 sn** |
| `fa7f34eea` (2026-09) | GTP1 MM Context, 1 bayt okuma | bulunamadı | bulunamadı |
| `a51df637a` (2026-04) | SBI PLMN listesi | bulunamadı | (uygulanmadı: JSON girdisi zaten tam boyutlu) |
| `ad7456b75`, `cdcd97e1b`, `8f25f3bea` | TLV / NAS / PFCP | ölçülemedi: geri alma güncel koda uymuyor | — |

**Sonuç:** ölçülebilen 7 hatadan taban fuzzing **4/7**, kuyruk
zehirlemesiyle **5/7**.

**Kuyruk zehirleme nedir:** upstream harness'ler her girdiyi 8 KB'lık bir
paket tamponuna kopyalıyor; girdiyi birkaç bayt aşan okumalar tahsis edilmiş
alanın içinde kaldığından ASan bunları göremiyor. 5GENT, kullanılmayan
kuyruğu ASan'a zehirli gösteriyor (`kuyruk_zehirle.py`,
`kuyruk-zehirleme.patch`). Dürüstlük notu: bu yöntem kaçırılan örneklere
bakıldıktan sonra eklendi (ayar sonrası); mekanizma geneldir ve dokunulmamış
main'de yanlış alarm üretmedi.

## 2. Yaşam döngüsü hataları (UAF / double-free) — varyant tarayıcı

Yöntem: 14 düzeltme commit'i için düzeltme öncesi/sonrası ağaçlar tarandı;
"bulundu" = düzeltmenin dokunduğu satırların yakınında öncesinde olup
sonrasında kaybolan aday (`varyant_olc.py`).

| Tarayıcı sürümü | Yeniden bulunan | Güncel main'de aday / gerçek |
|---|---|---|
| v3 (önceden belirlenmiş) | **0/14** | 5 / 5 |
| v4 (alan ifadeleri + iki argümanlı havuz iadesi; ayar sonrası) | **1/14** (`78a993c48`) | 6 / 5 |

Kaçırılanların çoğu fonksiyonlar arası ya da durum bağımlı (ör. cevabı
göndermek akışı kapatıyor, akış da işlemi siliyor) — bu sezgisel tarayıcının
erişimi dışında. Tarayıcı dar bir sınıfın varyantlarını bulmakta iyi, genel bir
yaşam döngüsü dedektörü değil.

v4'ün güncel main'de bulduğu yeni aday: UPF `upf_sess_remove()` —
`sess` havuza iade edildikten sonra `sess->apn_dnn` okunuyor (2023'ten beri,
v2.6.3). Aynı havuz-içi sınıf; **yalnız statik, dinamik doğrulanmadı.**

Dış işaret: bu sınıfın AUSF örneğini bakımcı 2026-11-23'te (`068881e88`)
kendisi düzeltti; UDM/NSSF/PCF örnekleri main'de (`561e1af43`) hâlâ duruyor.

## Dosyalar

- `ayristirici_kume.json`, `fuzz_olc.py`, `fuzz_sonuc.json`, `fuzz_sonuc_kuyruk_zehirli.json`
- `yasam_dongusu_kume.json`, `varyant_olc.py`, `varyant_sonuc.json` (v3), `varyant_sonuc_v4.json`
- `kuyruk_zehirle.py`, `kuyruk-zehirleme.patch`
