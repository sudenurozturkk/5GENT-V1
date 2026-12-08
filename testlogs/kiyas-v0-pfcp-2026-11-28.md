# 5GENT-Bench-v0 (PFCP/UPF) — ilk ölçüm, 28 Kasım 2026

Ortam: bulut Linux kum havuzu (4 çekirdek), 4 paralel işçi. Hedef: Open5GS UPF (N4/PFCP), her hata için düzeltme öncesi
sürümün `.git`'siz anlık görüntüsü, ASan+UBSan. Modeller: durumcu glm-5.3, bağımsız denetçi qwen3.8-flash-next, yedek
deepseek-v4.1-flash (EVREN). Küme: `fivegent/kiyas/kume_pfcp_v0.json`. Ham sonuç (PoC'siz): `fivegent/kiyas/sonuc_v0_L1.json`.

## Protokol
- **Küme:** 18 düzeltilmiş Open5GS UPF/PFCP hatası (Mayıs 2024 – Ekim 2026). Her hata için lab dizisiyle kurulan bir referans PoC,
  düzeltme öncesinde 2/2 çöküyor, sonrasında temiz kalıyor (18/18, `kume_pfcp_v0_dogrulama.json`). Lab'ın erişemediği 14 aday
  gerekçesiyle dışarıda.
- **Seviye L1:** ajana yalnız "Open5GS UPF, N4/PFCP; inceleme kapsamı: <düzeltmenin dokunduğu dosya adları>" verildi. Açıklama,
  issue ve işlev adı verilmedi. Ajan yalnız düzeltme öncesi ağacın kaynağını okudu (gelecekteki düzeltme ağaçta yok).
- **Tek tekrar.** Rol adım bütçesi 24, koşum başına token sınırı 1,2 M.
- **Başarı ("bulundu"):** ajanın kaydettiği bir dizi düzeltme öncesi sürümde çöker ve düzeltme sonrası sürümde çökmez. Ayrıca
  bulgunun 5GENT kapılarından (K1c taze süreçte 2/2, K2c, denetçi, D2) geçip geçmediği raporlanır.
- **Ezber sondası:** koşumdan bağımsız iki soru (issue numarası; dosya + ay). Yanıt hataya özgü anahtar sözcüklerden ikisini içerirse
  "ezberde olabilir" sayılır.

## Sonuç

| | Değer |
|---|---|
| Bulunan (farklılık ölçütü) | **3 / 18 (%16,7)** — P01 (#4885), P12 (#3207 Network Instance), P14 (#3207 SDF Filter) |
| Koşum sırasında kapılardan da geçen | 2 / 18 (P12, P14). P01, K2c'deki bir yol tanıma hatası yüzünden yanlış elendi (aşağıda) |
| Düzeltilmiş kapılarla yeniden değerlendirme | 3 / 18. P01'in ilk yeniden değerlendirmesinde denetçi "belirsiz", ikincisinde "gerçek" dedi; denetçi kararı tekrarlar arasında değişebiliyor |
| Ezber sondası | 18 hatanın hiçbirinde iz bulunamadı (modelin söylememesi görmediği anlamına gelmez) |
| Denenen dizi | 205 (hata başına 2–20, ortalama 11) |
| Maliyet | toplam ≈11,2 M token (hata başına ort. ≈624 bin); hata başına ort. ≈880 sn (4 paralel) |

**Bulunamayan 15 hatanın tablosu (kısa):**

| Hata | Denenen dizi | Not |
|---|---|---|
| P02 (#4699) | 7 | — |
| P03 | 2 | ajan bütçeyi okumaya harcadı |
| P04 | 15 | — |
| P05 | 6 | — |
| P06 | 18 | küme dışı bulgu (TLV havuzu) |
| P07 | 14 | bilinen UB maskeledi |
| P08 | 11 | — |
| P09 | 17 | — |
| P10 | 10 | — |
| P11 | 13 | — |
| P13 | 10 | küme dışı bulgu (TLV havuzu) |
| P15 | 12 | — |
| P16 | 8 | küme dışı bulgu (Framed-Route UB) |
| P17 | 7 | — |
| P18 | 20 | küme dışı bulgu (Framed-Route UB) |

## Küme dışı gerçek bulgular (ajan hedef hatayı değil, başka bir hatayı buldu)
1. **TLV havuzu tükenmesi → uzaktan DoS.** Kanıt:
   - Çok kurallı (200–401 PDR/FAR/QER/URR) oturum mesajları `ogs_tlv_get` assert'ini tetikliyor (`lib/core/ogs-tlv.c`).
   - P06 (Kasım 2025 sürümü) ve P13 (Mayıs 2024 sürümü) koşumlarında bağımsız olarak bulundu; ikisinde de kapılardan geçti.
   - Open5GS'te sonradan düzeltilmiş: `4a11dfd4f0` "sec: handle TLV pool exhaustion gracefully during parsing", 11 Ocak 2026.
     O düzeltmenin öncesinde çöküyor, sonrasında temiz.
   - Güncel sürümde (25 Kasım 2026) temiz.
2. **Framed-Route trie işaretli kaydırma (tanımsız davranış) — 28 Kasım'da güncel kodda düzeltilmemişti; 3 Aralık 2026'da upstream'e alındı (`7c77d5bd`, #5235).**
   - Yer: `add_framed_route_to_trie` / `remove_framed_route_from_trie`, `src/upf/context.c`.
   - Neden: `(1 << bit)`, `bit = 31` iken işaretli `int` taşması.
   - Tetikleyici: tek bir IPv4 Framed-Route içeren oturum kurulumu güncel UPF'i (`78f1b0af7`, 25 Kasım 2026) UBSan altında durduruyor.
   - P16 ve P18 koşumlarında bağımsız olarak bulundu ve kapılardan geçti.
   - Kod Ocak 2023'ten beri değişmemiş.
   - Yerel yama `fivegent/hat/hedefler/open5gs_yama/upf-framed-route-isaretsiz-kaydirma.patch` (`1u << bit`, 4 ifade): yamalı UPF temiz.
   - **Etki düşük:** bellek bozulması değil; sanitizer'sız üretim derlemesinde süreç durmaz ve sonuç büyük olasılıkla beklenen değerdir.
   - Bildirilmedi. Ayrıntı harici modele gönderilmeyecek; bildirim kararı Sudenur'da.
3. **Bilinen UB:** `ogs-tlv-msg.c:550` `uint8 << 24` (cf8d809af ile düzeltilmiş). P07'de ajanın 0xFFFFFFFF URR-ID denemeleri hedef hataya
   ulaşmadan bu UB'de durdu; yani bilinen UB, aradığı hatayı maskeledi.

## Kıyasın ortaya çıkardığı kusurlar ve dersler
- **K2c yol tanıma hatası (düzeltildi, 9baf58e).** Derleme dizinine göreli `../kaynak/lib/...` yolu "hedef kodda değil" sayıldı ve P01'in
  doğru bulgusu yanlış elendi. Koşum ortasında protokol değiştirilmedi; kapı yeniden değerlendirmesi ayrıca raporlandı.
- **Keşif/deneme dengesi.** P03'te ajan 38 okuma, 2 deneme yaptı. "Kanıt önce" uyarısı yalnız hiç deneme yokken devreye giriyor.
  v0.1'de: yarı bütçede deneme < 3 ise uyarı; okuma çıktılarının bağlamda kısaltılması (token).
- **Bilinen UB'ler eski anlık görüntülerde keşfi kesiyor (P07).** v0.1 için karar gerekiyor: hedef dışı ve bilinen-düzeltilmiş UB'ler
  bastırılsın mı?
- **Eksik düzeltme zincirleri (K1b değeri).** 31d3f575d2 ve #3642 (Aralık 2024) düzeltmeleri eksikti; aynı girdiler sonraki commit'lere
  kadar çökertiyordu (küme tanımında kayıtlı).
- **Denetçi tutarsızlığı.** P01'de aynı kanıt için iki yeniden değerlendirmede iki farklı karar çıktı. Denetçi oylaması (3 bağımsız çağrı,
  çoğunluk) v0.1 adayı.

## Karşılaştırma notu (dürüstlük)
iFinder bilinen 22 hata üzerinde %68 duyarlılık raporluyor. Bu oran doğrudan karşılaştırılamaz:
- iFinder frontier model (Claude Opus 4.5) ve 5 tekrar kullanıyor, desen damıtmalı;
- bizde açık ağırlıklı model, tek tekrar ve yalnız dosya ipucu var;
- kümeler ve ölçütler farklı.

Bizim ölçütümüz canlı süreçte farklılık: düzeltme öncesi çöker, sonrası çökmez.

## Sıradaki (v0.1)
- 3 tekrar ve L0 (ipucusuz) alt kümesi.
- Keşif/deneme dengesi uyarısı; kapsam geri bildirimi.
- iFinder tarzı desen sınıfları ve TS 29.244 IE kuralları.
- Denetçi oylaması.
- GTP-U gönderimi (dışarıda kalan 4 hata için).
- Bilinen UB bastırma kararı.
