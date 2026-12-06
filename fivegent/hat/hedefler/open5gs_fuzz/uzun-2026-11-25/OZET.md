# Uzun koşum — kapsam eğrisi (25 Kasım 2026)

Ortam: bulut sandbox, 2 çekirdek, üç hedef paralel; havuz zehirlemeli ASan
libFuzzer derlemesi. Parça 0 = 6 dk (tek başına/ikili), parça 1–6 = 9'ar dk
(üçlü paralel). Korpus parçalar arasında korundu. Toplam ≈ 60 dk/hedef.

| Hedef | 6 dk | 15 dk | 24 dk | 33 dk | 42 dk | 51 dk | 60 dk | Son 27 dk artış | Çökme |
|---|---|---|---|---|---|---|---|---|---|
| ngap_message_fuzz | 1290 | 1326 | 1342 | 1354 | 1356 | 1366 | 1369 | +15 (%1,1) | 0 |
| nas_5gs_message_fuzz | 1250 | 1269 | 1273 | 1274 | 1274 | 1274 | 1274 | +0 | 0 |
| sbi_request_fuzz | 12301 | 12509 | 12641 | 12711 | 12780 | 12894 | 13010 | +299 (%2,4) | 0 |

(değerler: kenar kapsamı `cov`)

Yorum: NAS 24. dakikadan sonra tamamen doydu; NGAP neredeyse doydu
(son 27 dk'da %1,1); sbi_request yavaş ama sürekli büyüyor (JSON/HTTP
ayrıştırıcının geniş yüzeyi). 60 dakikada üç hedefte de bellek-güvenliği
çökmesi yok.

## Devam: parça 7–12 (aynı akşam, NAS doyduğu için bırakıldı)

NGAP ve sbi_request ikili paralel, her biri bir tam çekirdek; 6 × 9 dk.
Toplam ≈ 114 dk/hedef.

| Hedef | 60 dk | 69 | 78 | 87 | 96 | 105 | 114 dk | Son 54 dk artış | Çökme |
|---|---|---|---|---|---|---|---|---|---|
| ngap_message_fuzz | 1369 | 1378 | 1380 | 1386 | 1386 | 1389 | 1389 | +20 (%1,5) | 0 |
| sbi_request_fuzz | 13010 | 13142 | 13383 | 13461 | 13609 | 13698 | 13790 | +780 (%6,0) | 0 |

Yorum: NGAP son 27 dakikada yalnız +3 kenar — pratikte doydu. sbi_request
iki saatte de durmadı (+%6); bu hedef saatler/günler ölçeğinde koşumu hak
ediyor. İki saatlik koşumda bellek-güvenliği çökmesi yok.
