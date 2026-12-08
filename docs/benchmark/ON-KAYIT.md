# 5GENT kör sınav v2 — ön kayıt

**Yazıldığı tarih:** 8 Aralık 2026. Bu belge, kümesi henüz var olmayan bir sınavın kurallarını sonuçlardan ÖNCE sabitler.
Belgenin commit'i (git geçmişinde bu dosyayı ekleyen commit) dondurma noktasıdır. Koşumdan sonra bu belge değiştirilmez;
değişiklik gerekirse ayrı bir "sapma" kaydıyla, gerekçesi ve tarihiyle eklenir ve sonuç raporunda ayrıca gösterilir.

## Neden v2
Kör sınav v1 (29 Kasım – 2 Aralık 2026; `testlogs/kor-sinav-v1-*`) ön kayıtlıydı ve dürüst bir olumsuz sonuç verdi
(kör alt kümede katalog 0/7, ajan 0/7). Ancak üç zayıflığı vardı ve v2 bunları hedefler:
1. **Küme geçmişten seçildi.** Seçimi yapan ekip bu hataların bir kısmını önceden görmüştü; model de eğitim verisinden
   biliyor olabilir. v2'nin kümesi, bu belgeden **sonra** düzeltilen hatalardan oluşur.
2. **Bağımsız tabanlar eksikti.** v2, aynı hedef ve ölçütle üç dış taban koşar.
3. **Yanlış pozitif ölçülmedi.** v2, düzeltilmiş sürümlerdeki "bulgu" oranını ayrıca ölçer.

## Küme seçimi (otomatik, sonradan değiştirilemez)
- **Kaynak:** `open5gs/open5gs` `main` dalı.
- **Pencere:** bu belgenin commit zamanından 4 Ocak 2027 23:59 UTC'ye kadar `main`'e giren commit'ler.
- **Kapsam:** `src/upf`, `src/smf`, `lib/pfcp`, `lib/gtp`, `lib/sbi`, `lib/nas`, `lib/core` altındaki `.c` dosyalarına dokunan.
- **Konu satırı düzenli ifadesi** (büyük/küçük harf duyarsız):
  `crash|assert|dos|overflow|out-of-bound|oob|null|invalid|reject|validate|prevent|harden|abort|underflow|use-after|uaf|leak|double free|bound`
- **Çıkarılanlar:** yalnız test/belge/derleme dosyasına dokunanlar; 5GENT ekibinin Open5GS'e bildirdiği düzeltmeler
  (`docs/guvenlik/bildirim/`); yeniden adlandırma ve biçimlendirme commit'leri.
- **Uygulama:** pencere kapandıktan sonra seçim kuralı bir kez, insan seçimi olmadan uygulanır; çıkan liste ve Open5GS
  `main` başının özeti sonuç raporunun ilk satırına yazılır. Liste 3'ten azsa sınav koşulmaz ve bu da raporlanır.
- **Kâhin sınıflandırması:** her hata, sonuçlar görülmeden yalnız konu satırı ve diff'e bakılarak "çökme beklenir" ya da
  "kâhin dışı olabilir" diye etiketlenir; etiket sonuç dosyasından önce commit'lenir.

## Dondurulanlar
- 5GENT kodu, desen kataloğu, ajan istemleri: bu belgenin commit'indeki hâl. Koşum sırasında hata düzeltmesi gerekirse
  v1'deki gibi "koşum sırasında değişen araç" kaydı tutulur; desen ve ölçüt değiştirilmez.
- Model: koşumdan önce sabitlenen tek bir model ve sürüm; adı ve bilgi kesim tarihi (sağlayıcının yayımladığı) raporda.
- Bütçe (hata başına, her kol için aynı): 60 dakika duvar saati, ajan kolunda en çok 2 M token.
- Tekrar: her kol her hata için 3 bağımsız tekrar.

## Kollar
| Kol | Ne | Model |
|---|---|---|
| T1 | Open5GS'in in-tree libFuzzer harness'leri (`tests/fuzzing/`), ASan, aynı bütçe | yok |
| T2 | 5GENT modelsiz durumlu mutasyon taraması (`kiyas/taban.py`, desensiz) | yok |
| T3 | Kapısız tek model: aynı model, aynı araçlar, kanıt kapıları kapalı; modelin "buldum" dediği her şey sayılır | var |
| 5GENT | Tam hat: ajanlar + dondurulmuş katalog + kanıt kapıları (K1/K2/D1/D2/Y1/Y2) | var |

## Ölçütler
- **Bulundu:** düzeltme öncesi sürümde 3 tekrarın en az 2'sinde çöker, düzeltme sonrası sürümde 3/3 temizdir, **ve** çökme
  düzeltmenin dokunduğu `.c` dosyalarındadır. (v1 ile aynı; dosya dışı farklılıklar ikincil gözlem olarak ayrı sayılır.)
- **Yanlış pozitif:** kolun "bulgu" olarak raporladığı ama düzeltme SONRASI sürümde de aynı şekilde tetiklenen ya da hiç
  yeniden üretilemeyen her şey. Kol başına oran: yanlış pozitif / raporlanan bulgu.
- **Birincil metrik:** kör kümede bulunan hata sayısı (kol başına) ve yanlış pozitif oranı.
- **İkincil:** ilk bulmaya kadar geçen süre, token, kâhin dışı hatalarda davranış.

## Ezber denetimi
Koşumdan önce `kiyas/ezber.py` aynı modelle kümeye uygulanır. Ezber işareti alan hatalar raporda ayrı satırda gösterilir;
birincil metrik hem tüm küme hem ezber işaretsiz alt küme için verilir.

## Analiz ve raporlama
- Sonuç dosyası: `testlogs/kor-sinav-v2-sonuc-<tarih>.md`. Olumsuz ve sıfır sonuçlar dahil her kol, her hata yayımlanır.
- Küme küçük olacağı için istatistiksel genelleme iddiası yapılmaz; yalnız sayılar, tekrarlar ve güven aralığı yerine ham
  tekrar sonuçları verilir.
- Ön tahmin (sonuçtan önce): 5GENT kör kümede T1'den fazla hata bulmayabilir; beklenen ana fark yanlış pozitif oranında
  (kapılar sayesinde 5GENT ≤ T3). Bu tahmin yanlış çıkarsa öyle yazılır.

## Takvim
| Tarih | Adım |
|---|---|
| bu commit | Ön kayıt dondurulur |
| 4 Ocak 2027 | Pencere kapanır; küme otomatik seçilir, kâhin etiketleri commit'lenir |
| 5–10 Ocak 2027 | Ezber denetimi, dört kol × 3 tekrar |
| 12 Ocak 2027 | Sonuç raporu |
