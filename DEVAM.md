# DEVAM — free5GC ikinci hedef (dal `gelistirme/free5gc-hedef`)

Ara durum notu, 8 Aralık 2026 (bulut Linux kum havuzu). Birleştirmeden önce silinecek ya da rapora taşınacak.

## Nerede
- Kaynak (depoya konmaz): `/tmp/hedefler/{free5gc-nas,free5gc-ngap,go-pfcp,free5gc-amf,free5gc-smf,free5gc-upf}`;
  sabit commit'ler `fivegent/hedefler_go/free5gc/surumler.json`, çekme betiği `kaynak_cek.sh`. Go araç zinciri go1.26.2.
- Yeni kod: `fivegent/hedefler_go/olcum.py` (kol ölçümü, bilinen imza süzgeci, kapsam yeniden oynatma, bwrap içinde),
  `fivegent/hedefler_go/free5gc/erisim.py` (NF erişilebilirlik ön denetimi + recover tablosu),
  düz harness'ler `fivegent/hedefler_go/free5gc/harness/`, profiller `fivegent/ajan/profiller/free5gc-{ngap,pfcp}.json`.
- Test: `fivegent/hedefler_go/test_hedefler_go.py` — 19 geçti, 0 kaldı.

## Ölçülenler (ham sonuç `/tmp/f5/olcum/<hedef>-<kol>/sonuc.json`, 600 sn, -parallel=2)
- Upstream kol: NAS/NGAP/PFCP'de yeni panik yok (NAS upstream harness'i Parse içindeki recover yüzünden paniği göremez).
- Düz kol: NAS 10 imza (hepsi Parse/ParseGSM içinde, kütüphane recover'ı hataya çevirir), PFCP 21 erişimci imzası, NGAP 0.
- 5GENT (EVREN) NAS taraması: 10 triaj, 2 derin, kanıt yok. Harcama şimdiye kadar ≈0,17 CR.

## Kapı sonuçları (yeni)
- go-pfcp: düz kolun 21 çökme girdisinden 20'si go-pfcp ana dalında (57beee6, 25 Kasım 2026) zaten düzeltilmiş -> "bilinen".
  Kalan 1: `IE.DLBufferingSuggestedPacketCount` başlık Length'ine güveniyor (kök: `IE.UnmarshalBinary` başlıktan ibaret IE'yi boş yükle
  kabul ediyor). K1 2/2, Y1 geçti; yama `fivegent/hedefler_go/free5gc/yamalar/`. free5GC SMF/UPF bu erişimciyi çağırmıyor.
- nas: 10 imzadan 9'u nas ana dalında (ff5ea67) düzeltilmiş. Kalan 1: `IntegrityProtectionMaxDataRate.UnmarshalBinary` uzunluk
  denetimi yok; ParseGSM recover'ı yakalıyor -> SMF'de hata dönüşü, çökme yok. K1 2/2, Y1 geçti, upstream birim testleri geçiyor.
- sdf-filter imzaları: UPF d586d8c'den beri kendi tarafında denetliyor -> UPF'de erişilmez.
- 5GENT NAS harness'i dönen hatayı yok saydığı için recover'lı paniği göremedi; NAS profil yönergesi düzeltildi (ikinci koşum yapılacak).

## Arka planda
- `tarama.sh ngap` sonra `pfcp` (EVREN), PFCP Y2 (yamalı go-pfcp, 180 sn, `/tmp/f5/y2-pfcp`).

## Sıradaki 3 adım
1. PFCP `sdf-filter.go` imzaları: UPF `SDFFilter()` çağırıyor ve işleyiciler recover→Fatalf olan main goroutine'inde;
   UPF'in kullandığı eski go-pfcp (d5a9c1f) ile yeniden üretim 2/2, yerel yama, yamasız/yamalı farklılık.
2. 5GENT taramasını NGAP ve PFCP'de koş; üretilen harness'leri `olcum.py --kol fivegent` ile 600 sn ölç; NGAP upstream'deki `?` imzasını incele.
3. `-race` kısa koşumu, ölçüm tablosu ve `testlogs/free5gc-2026-12-XX.md` raporu.
