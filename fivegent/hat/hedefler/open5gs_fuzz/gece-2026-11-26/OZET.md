# Gece koşumu — sbi_request_fuzz (25→26 Kasım 2026, 23:36–06:44)

Ortam: bulut sandbox, 2 çekirdek; havuz zehirlemeli ASan libFuzzer derlemesi;
iki libFuzzer süreci ortak korpusla (`-reload=1`), 51 parça × 8 dk, her
parçadan sonra korpus `-merge=1` ile küçültüldü. Başlangıç korpusu akşamki
114 dakikalık koşumdan (13.790 kenar).

- Duvar saati: ~7,1 saat (≈ 13,6 çekirdek-saat fuzzing)
- Toplam koşum: **672.867.414 girdi**
- Bellek-güvenliği çökmesi / assert / OOM: **0**
- Kapsam: 13.790 → **16.974 kenar (+%23)**; son korpus 7.691 girdi

| Parça | Saat (yaklaşık) | Kenar (cov) |
|---|---|---|
| 1 | 0,1 sa | 13.991 |
| 6 | 0,8 sa | 14.754 |
| 12 | 1,7 sa | 15.379 |
| 18 | 2,5 sa | 15.789 |
| 24 | 3,4 sa | 16.126 |
| 30 | 4,2 sa | 16.367 |
| 36 | 5,0 sa | 16.524 |
| 42 | 5,9 sa | 16.732 |
| 48 | 6,7 sa | 16.900 |
| 51 | 7,1 sa | 16.974 |

Yorum: büyüme yavaşlıyor ama durmadı — ilk saatte ~+960 kenar/saat, son iki
saatte ~+215 kenar/saat (logaritmik eğri). sbi_request, NAS/NGAP/PFCP/GTP'nin
aksine saatler ölçeğinde hâlâ yeni kod buluyor (geniş HTTP/JSON/OpenAPI
yüzeyi). 673 milyon girdide bile bellek hatası çıkmaması, bu harness'in
kapsadığı yüzeyin girdi fuzzing'i açısından olgun olduğunu gösteriyor;
bu kampanyadaki doğrulanmış bulgular hata/zaman aşımı yollarından geldi.
