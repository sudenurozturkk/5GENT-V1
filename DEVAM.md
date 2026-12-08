# DEVAM — AMF NGAP/NAS canlı lab (dal `gelistirme/amf-ngap-lab`)

Ara durum notu (8 Aralık 2026, bulut Linux kum havuzu). Birleştirmeden önce silinecek ya da rapora taşınacak.

## Neredeyiz
- **Çalışıyor (canlı doğrulandı):** saf Python SCTP-over-UDP (RFC 6951) istemcisi → Open5GS AMF (usrsctp arka ucu) →
  NG Setup → Registration Request → 5G-AKA (RES* kabul) → Security Mode Complete (NIA2 MAC kabul) → Registration Accept →
  Registration Complete → Deregistration → UE Context Release. Altyapı: NRF/AUSF/UDM/UDR/PCF/NSSF + yerel mongod.
- Yeni dosyalar (`fivegent/lab/`): `sctp_udp.py`, `ngap.py`, `nas5g.py`, `amf_lab.py`, `amf_tarama.py`, `amf_kapilar.py`,
  `amf_derle.sh`, `test_amf_lab.py` (venv'de 38 geçti / 0 kaldı; sistem python'unda pycrate yoksa ATLANDI).
- `pyproject.toml`: isteğe bağlı `amf-lab` extra'sı (pycrate, cryptography, pymongo); `uv.lock` güncellendi.
- **İlk tarama (756 dizi) #107'de kesildi** (çalışan süreç yeniden başlatıldı). O ana kadar 2 çökme adayı:
  `ngap|ng_setup:DefaultPagingDRX:ie_deger=0B` ve `...:uzunluk=0` → `lib/asn1c/common/aper_opentype.c:43:6`.
  Henüz kapılardan (taze süreçte 2/2, yığında ağ girişi) GEÇİRİLMEDİ; teyitsiz.

## Yollar (konteyner içi, depoda değil)
- Open5GS kaynağı + derleme: `~/amf-lab/open5gs` (main `57a80503`), `~/amf-lab/open5gs/build-lab` (ASan+UBSan+kapsam,
  `lib/sctp/meson.build` yerel olarak usrsctp'ye çevrildi). Yeniden derleme: `bash fivegent/lab/amf_derle.sh ~/amf-lab`.
- mongod: `~/amf-lab/mongo/mongodb-linux-x86_64-ubuntu2404-8.0.4/bin/mongod`
- Python ortamı: `.venv` (`uv pip install pycrate cryptography pymongo`).
- Tarama çıktısı: kum havuzu geçici dizini `k1/` (kayit.jsonl, iz.jsonl, profil/).

## Arka planda
- Şu an hiçbir şey (tarama süreci öldü).

## Sıradaki 3 adım
1. Taramayı `--baslangic 107` ile sürdür (kapsam dizini aynı), bitince `amf_kapilar.py` ile adayları kapılardan geçir.
2. `aper_opentype.c:43` adayının kök nedenini incele; gerçekse yerel yama + yamasız/yamalı farklılık (F kapısı).
3. Kapsam raporu (`kapsam.py` ile src/amf, lib/ngap, lib/nas), testlog raporu `testlogs/amf-ngap-lab-2026-12-XX.md`.
