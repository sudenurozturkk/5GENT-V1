# 5GENT — Deney kampanyası (25 Kasım 2026)

**Soru:** Hattı daha çok test edip sonuçlara göre iyileştirelim; daha çok
zafiyet bulabilir miyiz, bulamıyorsak neden?

**Ortam:** izole bulut sandbox (2 çekirdek), Open5GS 2.8.0 yerel ASan
derlemesi; referans klon HEAD `dc7dbca2` (tam geçmiş). Yalnız loopback,
yalnız açık kaynak hedef. Exploit kodu yazılmadı.

## Yöntemler ve ölçümler

| Yöntem | Ne yapıldı | Sonuç |
|---|---|---|
| Varyant analizi (`open5gs_varyant/varyant_tara.py`) | Bilinen UAF desenini ("serbest bırak, sonra kullan") kod tabanında arama | v1: 16 aday, %31 kesinlik → v3: 5 aday, 5 doğru, kaçırılan yok. Not: kurallar aynı kod tabanında ayarlandı (iyimser olabilir); ayarlanmamış v2.4.9'da upstream'in 2022'de düzelttiği gerçek bir örneği (`f020732ce`) yakaladı. |
| Havuz zehirlemesi (`open5gs_varyant/havuz-zehirleme.patch`, yalnız yerel) | `ogs_pool` iade edilen düğümleri ASan'a görünür kılma | 4 havuz-içi "bırakıldıktan sonra okuma" adayından 2'si (PCF, UDM) canlı ASan raporuyla doğrulandı; ayrıca zamanlayıcı callback'i içinden kendi zamanlayıcısını silme kusuru (PFCP xact, 2019'dan beri; upstream 2023'te #2072 ile ilkesini kısmen uygulamış) çalışma anında yakalandı. 1 yanlış alarm (önceden doldurulan UE-IP havuzu) bulunup giderildi. |
| Hata enjeksiyonu (`open5gs_hata_enjeksiyonu/`) | LD_PRELOAD ile sistem çağrısı hataları, 8 NF | 187 koşum: 109 tolere, 28 temiz çıkış, 39 assert (hepsi başlangıçta), 11 ASan → tekilleştirme sonrası 1 tekil bulgu (`ogs_sock_socket` UAF, 8 NF'de). Canlı istek sırasında 10 çalışma-zamanı enjeksiyonunun 10'u tolere edildi. |
| Uzun girdi fuzzing'i (`open5gs_fuzz/uzun_kosum.sh`, `doyum_analizi.py`) | 8 upstream harness, havuz zehirlemeli ASan, 6'şar dk | Bellek-güvenliği çökmesi yok. 1 assert (nnrf, harness yapıtı), 1 OOM (ngap, küresel durumda bellek birikimi; LeakSanitizer sızıntı raporlamadı). Doyum tablosu: `open5gs_fuzz/doyum-2026-11-25.json`. |

## Neden daha çok bulamıyoruz (veriye dayalı)

1. **Doyum hedefe bağlı.** Koşumun ikinci yarısında PFCP/GTP/sbi_sm_context
   0–5 yeni kenar ekledi (doymuş); NGAP +70, NAS +32, sbi_request +190 ile
   hâlâ büyüyor — uzun koşum burada anlamlı.
2. **Kusurlar girdi fuzzing'inin ulaşmadığı yerlerde.** Bu kampanyadaki tüm
   doğrulanmış bulgular hata yollarında, zaman aşımı yollarında ya da
   zamanlayıcı callback'lerinde çıktı; hiçbiri ayrıştırıcı girdisinden değil.
3. **ASan'ın kör noktası: özel havuz ayırıcısı.** `ogs_pool` tek büyük bir
   tahsis olduğu için havuz içi UAF'ler normal ASan'da görünmez; yerel
   zehirleme olmadan bu kampanyanın havuz bulguları hiç raporlanmazdı.
4. **Harness yapıtları.** Upstream bir harness, gerçek kodun yapmadığı bir
   sırayla durum makinesini başlatıp assert üretti; doğrulayıcı bunu doğru
   biçimde "olası yanlış alarm" etiketledi.

## Hatta yapılan iyileştirmeler

- `siniflandirici.py`: assert sarmalayıcıları (`ogs_abort`, `__assert_fail`,
  `pthread_kill`) suçlu sayılmıyor; kesin assert konumu ve koşulu okunuyor.
- Yeni bileşenler: varyant tarayıcı, havuz zehirlemesi, hata enjeksiyonu
  shim'i + tarayıcı + tekilleştirmeli triyaj, kapsam doyum analizi, fuzz
  günlüğü süzgeci (harness'ler 6 dakikada 6,9 GB log üretiyordu).
- Testler: `testler/test_kampanya_eklentileri.py` 11/11; mevcut 96 test geçiyor.

## Düzeltme

`ogs_sock_socket` UAF'nin kökeni önceki belgelerde `465273d1` (2025-12-22)
yazıyordu; bu, sığ klonun sınır commit'iydi. Gerçek köken `bd080f509`
(2022-12-09), ilk sürüm v2.6.1.

## Sınırlar ve sonraki adımlar

- Bulguların hiçbiri upstream'e henüz bildirilmedi (başvuru öncesi gizlilik).
  Web aramasında `ogs_sock_socket` ve SBI xact bulguları için eşleşme
  bulamadık; bu "bildirilmemiş" demek değil.
- Havuz-içi bulgularda bellek üzerine yazılmadığı için etki şu an düşük/örtük;
  exploit edilebilirlik araştırılmadı.
- Sıradaki: NGAP/NAS/sbi_request için daha uzun koşum; hata enjeksiyonunu canlı
  trafikle daha çok NF'ye yaymak; havuz zehirlemesini kalıcı derleme seçeneği
  yapmak.
