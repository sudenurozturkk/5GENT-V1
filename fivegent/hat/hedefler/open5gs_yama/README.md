# ogs_fqdn_parse — girdi sınırı yaması (YEREL; upstream'e GÖNDERİLMEDİ)

**Tarih:** 26 Kasım 2026. **Hedef:** Open5GS `78f1b0a` (upstream `main` ile aynıydı), `lib/proto/types.c`.
**Durum:** yerel yama + doğrulama. Bakımcıya bildirim ve PR gönderimi Sudenur'un kararıdır (başvuru sonrası). Çökme girdisi depoya KONMADI.

## Hata
`ogs_fqdn_parse(dst, src, length)` sınır denetimini yalnız ÇIKTI konumuyla yapıyor: `(j + len + 1) > length`. Sıfır uzunluklu
etiket girdi konumunu (`i`) ilerletir, `j`'yi ilerletmez; sonraki etiketin uzunluk alanı `src[length]` ve ötesinden okunabilir
ve `len` bayt `dst`'ye kopyalanır (`memcpy(&dst[j], &src[i], len)`). Model harness'i (tam boyutlu `malloc` tampon) ASan ile yakaladı;
kaynak okuması ve Python simülasyonu aynı sonucu verdi.

**Etki doğrulanmadı.** Çağıranlar (`lib/nas/5gs/ies.c`, `lib/nas/eps/ies.c`, `lib/gtp/v1/types.c`) kaynağı sabit boyutlu diziden veriyor;
büyük olasılıkla komşu bellekten sınırlı okuma ve çıktıya kopya (yığın taşması değil). PFCP çağıranı `strlen` ile NUL'da durduğu için etkilenmiyor görünüyor.

## Yama
`ogs_fqdn_parse-giris-siniri.patch`: mevcut denetime `|| (i + len) > length` eklenir (girdi sınırı). Geçerli girdilerde davranış aynı.

## Doğrulama (ölçülen)
- `fqdn_fark_testi.c` (bağımsız; eski/yeni karşılaştırması, ASan+UBSan, tam boyutlu heap tamponu): **19.843.009 girdi** (uzunluk ≤3 için tümü + 3 milyon rastgele).
  Eski sürüm 13.325 girdide girdi dışını okuyor; yamalı sürüm bunların **hepsini reddediyor**; kalan 19.829.684 girdide sonuç ve çıktı **birebir aynı**; ASan/UBSan hatası yok.
- Model harness'inin üç eski çökme girdisi yamalı kütüphanede çökmüyor.
- Open5GS'in kendi `nas_5gs_message_fuzz` ve `gtp_message_fuzz` harness'leri yamalı kütüphanede 40 sn'de ≈1,25 milyon koşum, hata yok.

## Sınırlar
Tek derleme/sandbox; hata günlüğü iletisi değişti (`i:` eklendi). Yamanın upstream'in tercih edeceği biçim olduğu iddia edilmez; Open5GS bakımcısı farklı düzeltebilir.
