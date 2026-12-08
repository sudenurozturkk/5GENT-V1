# DEVAM — AMF NGAP/NAS canlı lab (dal `gelistirme/amf-ngap-lab`)

Durum (9 Aralık 2026, bulut Linux kum havuzu): görev tamamlandı; sonuç raporu `testlogs/amf-ngap-lab-2026-12-09.md`.
Birleştirmeden önce bu dosya silinebilir.

- Kural tabanlı tarama: 1188 dizi, 0 yeni çökme/kilitlenme; kapsam `src/amf` %21 → %36, NGAP işleyicileri 6 → 23/27.
- Model koşumu (EVREN): 92 dizi koşuldu, 0 bulgu, 0,0796 CR; kural tabanlının ulaşmadığı 7 işleve ulaştı.
- Bulgu B1: asn1c `aper_opentype.c:43` NULL+0 (UB, güvenlik açığı değil; upstream asn1c'de `51c9914` ile düzeltilmiş,
  Open5GS kopyasında yok). Kapılar K1c/K2c/F geçti.

## Açık işler (sıradaki 3 adım)
1. SMF + UPF'i labe ekle (mevcut UPF labı + SMF): PDU oturumu, handover hazırlığı, N2 SM iletileri.
2. Identity Request yolunu tetikleyen akış (çözülemeyen SUCI / bilinmeyen GUTI + kimlik yanıtı mutasyonları).
3. Çekirdek SCTP'li ortamda aynı dizilerin `KernelSctp` ile tekrarı.

Konteyner içi yollar (depoda değil): `~/amf-lab/open5gs` (build-lab = yamalı, build-lab2 = yamasız + bastırma),
`~/amf-lab/mongo/.../bin/mongod`.
