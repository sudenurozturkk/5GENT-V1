# 5GENT arayüzü (`fivegent/arayuz/`)

Koşumları başlatmak, canlı izlemek ve her bulgunun kanıt zincirini incelemek için yerel web arayüzü.
Yalnız Python standart kütüphanesi + tek sayfa (dış CDN yok): operatörün kapalı ağında çalışır.

```bash
export FIVEGENT_MODEL_UC=... FIVEGENT_MODEL_ANAHTAR=... FIVEGENT_MODEL_AD=glm-5.3   # sunucu tarafında kalır
python3 fivegent/arayuz/sunucu.py --port 8790 --kok /tmp
# terminaldeki "Erişim anahtarı" ile http://127.0.0.1:8790 adresinden giriş
python3 fivegent/arayuz/test_sunucu.py     # 28 güvenlik/işlev testi
```

## Ekranlar
| Ekran | İçerik |
|---|---|
| Gösterge paneli | koşum, çalışan, doğrulanan/yamalanan bulgu, elenen yanlış alarm, token; son koşumlar; bulgu sonuç dağılımı |
| Koşumlar | tür/durum filtresi, arama, canlı durum noktası |
| Yeni koşum | mod (geniş tarama / kırmızı takım / tekli ajan), hedef profili (C ya da Go), rol başına model, yedek model, token bütçesi, kapsam |
| Koşum → Özet | parametreler, model kullanımı (istek, token, hata, yedeğe geçiş), operasyon tur süreleri |
| Koşum → Bulgular | her hipotezin kanıt zinciri halkaları (K1, K2, D1, D2, Y1, Y2), bağımsız denetçi kararı ve D2'nin denetlediği alıntılar, ASan/panik özeti, harness kaynağı, renkli yama farkı |
| Koşum → Kapsam defteri | huni (E/T/D sayıları), işlev başına triaj riski, doğrulanan alıntı oranı, aşama; "bulamadık ≠ yok" notu |
| Koşum → Ekip akışı | kırmızı takım operasyonunun oynatılabilir haritası: lider, uzmanlar ve orkestratör ortak pano çevresinde; her ileti türüne göre renkli ok, zaman çizgisi (oynat/duraklat/sürgü), her ajanın amblemi ve sade dilde görevi; ajana tıklayınca **Yazdıkları / Baktıkları / Düşündükleri** (pano iletileri, araç çağrıları, modelin araç öncesi açıklaması ve sağlayıcının düşünme metni; zaman çizgisine göre süzülür); konuşan ajanın üstünde sade cümleli balon; iletiye tıklayınca tam metni, yanıt verdiği ileti ve kanıt kapıları; altta seçilen hipotezlerin K1–Y2 kapıları |
| Nasıl çalışır | altı adımlık resimli akış (ajan amblemleriyle), her kapının sade sorusu, hangi protokolün kim kiminle konuştuğu ve saldırganın nereden geldiği; teknik ayrıntılar katlanır bölümde |
| Sözlük | kanıt kapıları, protokoller, ağ parçaları, araçlar, hata türleri ve sonuç etiketleri için sade açıklama (ne yapar, neden önemli); aranabilir. Arayüzde noktalı altı çizili her terim ve her kapı halkası buraya bağlanır |
| Koşum → Ekip panosu | senaryo/hipotez/itiraz/destek/zincir/seçim/kanıt iletileri; hedefe tıklayınca ilgili iletiye gider; yazara göre süzgeç |
| Koşum → Denetim izi | her rol olayı ve araç çağrısı (argüman + çıktı) |
| Koşum → Günlük | arayüzden başlatılan koşumun canlı çıktısı |
| Koşum → Varyant defteri | yama → hata deseni → düzeltilmemiş kardeş adayları (güven, doğrulanan alıntı, kanıt sonucu) → elenenler |
| Koşum → Canlı lab | denenen dizi, odak başına özet ve kapsama defteri (hipotez, dizi, gözlem), kapılara giren diziler (JSON + yığın), assert haritası |
| Hedefler ve tipler | profiller (dil, hazır mı, derleme tarifi), kaynak tipi paketleri ve oyun kitapları |
| Kıyas (Bench) | 5GENT-Bench: yöntem başına bulunan/ölçülen, hata × yöntem tablosu (`fivegent/kiyas/sonuclar.json`, `kiyas/tablo.py` üretir; çökme dizisi içermez) |

Yeni koşum modları: geniş tarama, kırmızı takım, tekli ajan, **yamadan varyant analizi** (tarih, yama ve kanıt sayısı,
denetçi modeli) ve **canlı lab** (odaklar, rol adım bütçesi). Arayüzden başlatılan her canlı lab koşumu kendi yerel adres
çiftini alır; aynı anda iki UPF çakışmaz.

Sunum ve çevrimdışı gösterim için örnek operasyon: `python3 fivegent/arayuz/ornek_operasyon.py KOK` ardından
`python3 fivegent/arayuz/sunucu.py --kok KOK`. Bu veri 26 Kasım op1e kaydından özetlenmiştir ve ekranda "örnek veri" diye işaretlenir.

![](ekran/ekip_akisi.png) Ekip akışı (örnek veri, 9 Aralık 2026)

![](ekran/nasil_calisir.png) Nasıl çalışır (9 Aralık 2026)

Ekran görüntüleri `ekran/` altında (27 Kasım 2026, gerçek koşum verileriyle):

| | |
|---|---|
| ![](ekran/gosterge.png) Gösterge paneli | ![](ekran/kosumlar.png) Koşumlar |
| ![](ekran/bulgular.png) Bulgular ve kanıt zinciri | ![](ekran/pano.png) Ekip panosu |
| ![](ekran/varyant.png) Varyant defteri | ![](ekran/canli_lab.png) Canlı lab |
| ![](ekran/assert_haritasi.png) Assert haritası | ![](ekran/kapsam.png) Kapsam defteri |
| ![](ekran/yeni_kosum.png) Yeni koşum | ![](ekran/profiller.png) Hedefler ve tipler |

## Güvenlik (testlerle doğrulanır)
- Varsayılan bağlama `127.0.0.1`; ilk girişte açılışta basılan tek seferlik erişim anahtarı → `HttpOnly; SameSite=Strict` çerez.
- Değişiklik yapan her istek (`POST`) ayrıca `X-5gent-Istek: 1` başlığı ister (siteler arası istek koruması).
- `Content-Security-Policy: default-src 'self'`; tüm dinamik içerik `textContent` ile basılır (ajanların ya da kaynak
  kodun ürettiği metin sayfada çalışamaz).
- Model anahtarı tarayıcıya gitmez; model listesini sunucu çeker.
- Canlı lab ve varyant koşumu girdileri de doğrulanır (tarih biçimi, odak listesi yalnız bilinen adlar).
- Dosya erişimi yalnız koşum dizininde, yalnız `harness/` ve `yama/` kaynak dosyaları; çökme girdileri sunulmaz.
- Koşum başlatma girdileri doğrulanır (profil adı, işlev listesi, model adı biçimi, sayı aralıkları); komut kabukla değil argüman listesiyle çalışır.
