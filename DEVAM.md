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

## Arka planda
- Şu an çalışan iş yok.

## Sıradaki 3 adım
1. PFCP `sdf-filter.go` imzaları: UPF `SDFFilter()` çağırıyor ve işleyiciler recover→Fatalf olan main goroutine'inde;
   UPF'in kullandığı eski go-pfcp (d5a9c1f) ile yeniden üretim 2/2, yerel yama, yamasız/yamalı farklılık.
2. 5GENT taramasını NGAP ve PFCP'de koş; üretilen harness'leri `olcum.py --kol fivegent` ile 600 sn ölç; NGAP upstream'deki `?` imzasını incele.
3. `-race` kısa koşumu, ölçüm tablosu ve `testlogs/free5gc-2026-12-XX.md` raporu.
