# NF düzeyi erişilebilirlik sınamaları

Kütüphane paniğinin gerçek ağ fonksiyonu yolunda ne yaptığını sınayan küçük Go testleri. Kopyada çalıştırılır; asıl ağaca
ve depoya free5GC kaynağı konmaz. Çökme girdisi içermez: yükler yalnız biçim sınıflarıdır (boş, kesik uzunluk vb.).

| Dosya | Nereye kopyalanır | Ne gösterir |
|---|---|---|
| `upf_forwarder_sdf_test.go` | `free5gc-upf/internal/forwarder/` | go-pfcp `SDFFilterFields.UnmarshalBinary` paniğini tetikleyen yük sınıfları UPF'in `newPdi` yolunda hata ile reddedilir (UPF d586d8c denetimi). 8 Aralık 2026, 2/2. |

```bash
cp fivegent/hedefler_go/free5gc/erisim_testleri/upf_forwarder_sdf_test.go /tmp/kopya-upf/internal/forwarder/
cd /tmp/kopya-upf && GOTOOLCHAIN=go1.26.2 GOPROXY=off unshare -rn go test -count=1 -v -run TestSDFErisim ./internal/forwarder/
```
