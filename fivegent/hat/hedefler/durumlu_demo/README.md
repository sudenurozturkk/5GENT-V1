# durumlu_demo — 5GENT durumlu (stateful) demo hazırlığı

> Plan §3 [1]/[3] (durumlu derin yollar) için **hazırlık** parçası. Bu, canlı
> NF + UERANSIM ile stateful kampanyanın tekrar-üretilebilir, ağsız, izole bir
> çekirdeğidir. **Open5GS kodu DEĞİLDİR; SENTETİKtir.** "Yeni açık" iddiası yok.

## Niçin var

5G kontrol düzlemi **durumludur**: bir bellek hatası çoğu zaman yalnız bir
mesaj *dizisi* hedefi derin bir duruma sürdükten sonra ulaşılabilir. Durumsuz
(tek-mesaj) fuzzing bu sınıfı kaçırır. Bu demo tam da bunu izole ve ölçülebilir
biçimde gösterir — gerçek kampanya kurulmadan önce mekaniği ve durum-modelini
sabitler.

## Parçalar

- `nf_oturum.h/.c` — SENTETİK NF-benzeri oturum makinesi:
  `INIT → KAYITLI → KIMLIK_DOGRULANDI → OTURUM_KURULDU`. Zafiyetli işleyici
  (`OTURUM_GUNCELLE`, sabit `profil[32]`'ye sınır denetimsiz kopya) **yalnız en
  derin durumda** ulaşılır. `-DNF_YAMALI` guard = regresyon ayracı.
- `nf_harness.c` — 5GENT durumlu sürücüsü. İki kip:
  - öntanımlı (**DURUMLU**): fuzz girdisini mesaj dizisi olarak çözer, tek
    oturuma sırayla besler → doğru önekle derin duruma ulaşır → taşma.
  - `-DDURUMSUZ`: girdiyi tek mesaj sayar, taze oturuma besler → sıra-dışı
    reddedilir → derin duruma **asla** ulaşılmaz → taşma tetiklenemez.
- `durum_dizileyici.py` — **hedeften bağımsız** durum modeli: geçiş tablosundan
  BFS ile ulaşma dizisini (`erisim_dizisi`) üretir, tel biçimine kodlar
  (`tel_kodla`), tohum üretir (`tohum_uret`) ve saf-Python simülasyonla
  doğrular (`dizi_simule`). **Gerçek kampanyada bu model aynı kalır**; yalnız
  mesaj kodlayıcılar gerçek NAS/PFCP kodlayıcılarıyla ve geçişler gerçek 3GPP
  durum makinesiyle değiştirilir.
  - **Durum-farkındalıklı mutasyon (AFLNet-benzeri):** `durum_farkindalikli_mutasyon`
    mesaj-TİPİ dizisini (durum-geçiş iskeletini) korur, yalnız zafiyetli
    `OTURUM_GUNCELLE` gövdesini değiştirir → mutant **her zaman** derin duruma
    varır, mutasyon yalnız taşmayı tetikleyen alanı araştırır. Karşılaştırma
    tabanları: `naif_mutasyon` (durum-farkındasız bayt gürültüsü) ve
    `rastgele_tohum` (durum-modelsiz kör rastgele). `mutasyon_kampanyasi` üçünü
    saf-Python simülasyonla kıyaslar (deterministik; `tohumla` sabitiyle).
- `derle_calistir.sh` — dört vakayı tek koşuda üretir (aşağıdaki ölçüm).

## Çalıştırma

```bash
# Gereksinim: clang + libFuzzer/ASan runtime.
# Taze sandbox'ta yoksa (ÖNEMLİ: önce update):
sudo apt-get update && sudo apt-get install -y libclang-rt-18-dev

bash fivegent/hat/hedefler/durumlu_demo/derle_calistir.sh
python3 fivegent/hat/testler/test_durumlu.py
```

## Ölçülen sonuç (izole sandbox, clang 18.1.3, 2 çekirdek; 15 Kasım 2026)

| Vaka | Sürücü | Hedef | Sonuç |
|---|---|---|---|
| 1 | DURUMLU | YAMASIZ | **ASan stack-buffer-overflow** (gerçek çökme) |
| 2 | DURUMLU | YAMALI | çökme yok (guard çalışır = regresyon ayracı) |
| 3 | DURUMSUZ | YAMASIZ | **çökme yok** (derin duruma ulaşılamaz = stateful tezi) |
| 4 | DURUMLU | YAMASIZ | libFuzzer tohumdan yeniden-buldu (garantili demo) |

Vaka 1 vs 3 karşıtlığı projenin "durumlu derin yollar" iddiasının somut,
tekrar-üretilebilir kanıtıdır. Üretilen gerçek çökme hat [4] sınıflandırıcıdan
(bellek-guvenligi / stack-buffer-overflow) ve [5] doğrulayıcıdan
(gercek-acik-adayi) geçer.

### Mutasyon kıyası (saf-Python simülasyon; `python3 durum_dizileyici.py kampanya 300`)

| Strateji | Derin duruma ulaşma | Taşma koşulu |
|---|---|---|
| Durum-farkındalıklı (iskelet korunur) | **300/300 (%100)** | 223/300 (%74) |
| Naif (geçerli tohumun bayt gürültüsü) | 243/300 (%81) | 216/300 (%72) |
| Kör-rastgele (durum-modelsiz) | **0/300 (%0)** | 0/300 (%0) |

Kör-rastgelenin derin duruma **hiç** ulaşamaması, bir durum modeli olmadan
zafiyetli `OTURUM_GUNCELLE` işleyicisinin kapsam-dışı kaldığını gösterir;
durum-farkındalıklı mutasyon ulaşılabilirliği garantiler ve aramayı taşma
alanına yoğunlaştırır (CoreCrisis/AFLNet içgörüsünün 5GENT'taki uygulaması).
Bu kıyas **Python düzeyinde** (hedef durum makinesiyle birebir); gerçek kampanya
aynı stratejiyi canlı NF + UERANSIM üstünde koşar.

## Gerçek kampanyaya köprü (açık işler)

Bu demo **mekaniği ve durum-modelini** sabitler. Gerçek stateful kampanya için
gözetimli/gündüz turunda yapılacaklar:

1. Canlı NF ayağa kaldırma: Open5GS NF ikilileri (ASan derlemesi hazır —
   `../open5gs_nf_asan/`) + MongoDB + ağ ad-alanı (netns).
2. UERANSIM ile sahte gNB/UE bağlama (NAS/NGAP trafiği üretimi).
3. `durum_dizileyici`'nin geçiş tablosunu gerçek 3GPP kayıt→kimlik→oturum
   akışıyla, mesaj kodlayıcıları gerçek NAS/PFCP kodlayıcılarıyla değiştirme.
4. CoreCrisis deseni (literatür §8): LearnLib/TTT + taze-SUPI reset +
   probe-temelli çökme tespiti (kod Zenodo/GitHub'da — gözetimli turda incelenecek).

## Dürüst sınırlar

- Hedef **SENTETİK** (mekanizma gösterimi, güvenlik bulgusu değil).
- Durum makinesi dört durumlu ve sadeleştirilmiş; gerçek 3GPP akışı çok daha
  karmaşıktır (yeniden-iletim, zamanlayıcılar, paralel oturumlar yok).
- Durum-farkındalıklı mutasyon **model/Python düzeyinde** uygulandı ve
  simülasyonla doğrulandı; gerçek kampanyada aynı strateji canlı NF + UERANSIM
  üstünde (durum-farkındalıklı mutasyonlu bir fuzzer döngüsüyle) koşturulmalı.
  Kıyas sentetik durum makinesine göredir; gerçek 3GPP akışında oranlar değişir.
- Klon/ikililer repoya konmadı; reçete + kaynak + tohum + log sandbox'ta
  yeniden üretir.
