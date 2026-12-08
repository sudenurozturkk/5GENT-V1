# DEVAM — gelistirme/mantik-kahini (8 Aralık 2026)

**Durum:** Görevin 1–5. maddeleri tamamlandı ve itildi. Ayrıntılar `testlogs/mantik-kahini-2026-12-08.md` dosyasında.

## Derlenenler (oturum konteynerinde; kalıcı değil)

| Yol | Ne |
|---|---|
| `/tmp/open5gs_fuzz_build/open5gs/build_ubsan/src/upf/open5gs-upfd` | Open5GS 57a8050, ASan+UBSan (`-fno-sanitize=function,alignment -fno-sanitize-recover=undefined`) |
| `/tmp/o5gs_4762/build_ubsan/src/upf/open5gs-upfd` | Open5GS 9b2a3e3 (941e4cc^), aynı bayraklar; çalıştırırken `--zaman 1000000000` gerekir |

Arka planda çalışan bir iş yok.

## Sıradaki 3 adım

1. AMF labı birleşince `fivegent/kahin/nas_ngap.py` sözleşmesine göre olay yazımı bağlanmalı. Ardından NAS kuralları
   canlı koşulmalı.
2. Durumcu ajanla `canli_operasyon.py --mantik` modelli koşulmalı (`sira` odağı, ikinci CP eşi).
3. SBI için ilk kurallar yazılmalı (yetkisiz NF çağrısı). Reddedilen tekrar Establishment'ın kural temizleme gözlemi
   kurala çevrilmeli.
