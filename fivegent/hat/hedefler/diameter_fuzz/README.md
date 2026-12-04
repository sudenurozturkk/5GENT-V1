# 5GENT — Diameter harness'i (26 Kasım 2026, başlangıç)

Neden: freeDiameter'ın OSS-Fuzz projesi yok (26 Kasım kontrolü: `projects/freediameter`
bulunamadı), Open5GS'te Diameter harness'i yok; 2026 düzeltmelerinin bir kısmı
HSS/PCRF AVP işleme hatalarıydı. Tehdit modeli: S6a/Gx/Rx/Cx/SWx üzerinden kötü
niyetli bir Diameter eşi (ör. dolaşım/IPX ortağı).

Durum (26 Kasım, öğleden sonra): harness derleniyor ve koşuyor; 3GPP sözlükleri
yükleniyor; 7 tohum (CER, S6a AIR/ULR, Gx CCR, Rx AAR, Cx MAR, SWx MAR). İlk
tamamlanan koşum: 8 dk, 20,2 milyon girdi, 5639 kenar, çökme/sızıntı yok.
Ayrıntı ve sınırlar: `OZET.md`. Büyütülmüş küçük korpus: `korpus-2026-11-26.tar.gz`
(249 dosya).

Harness düzeltmeleri (ilk koşumda LeakSanitizer sahte sızıntı bildirdi; ikisi de
harness hatasıydı, freeDiameter hatası değil): (1) `fd_msg_parse_rules`'un
`pei_avp_free=1` ile döndürdüğü AVP serbest bırakılmıyordu; (2) tek seferlik
başlatma ayırmaları (gnutls sertifika listesi, sözlük eklentileri) girdiden
bağımsız "sızıntı" sayılıyordu → yalnız `kur()` içinde `__lsan_disable()`.

Kapsam sınırı: harness yalnız freeDiameter ayrıştırma/sözlük/kural/döküm yolunu
kapsıyor. 2026 düzeltmelerinin çoğu Open5GS'in kendi işleyicilerinde
(`src/hss/*-path.c`, `src/pcrf/*-path.c`); oraya ulaşmak için ikinci aşama
(işleyici harness'i, veritabanı çağrıları taklit edilerek) gerekiyor.

Kurulum: `kur.sh <open5gs_agaci> <calisma_dizini>` (build-fuzz yapılandırılmış olmalı).
