"""NGAP/NAS adaptör ARAYÜZÜ (AMF labı için). AMF labının kendisi burada değil: ayrı dalda (gelistirme/amf-ngap-lab)
yazılıyor; birleştirmede o lab bu arayüzü uygulayıp olayları JSON satırı olarak yazacak, kâhin de aynı kapıyla okuyacak.

SÖZLEŞME (fivegent/kahin/olay.py JSON satırı biçimi + aşağıdaki NAS alan adları). Kurallar (kurallar.json, K-NAS-*)
yalnız bu adlara bakar; adaptör başka ad kullanırsa ilgili kural 'degerlendirilemedi' sayar, sessizce geçmez.

  protokol   "NAS-5GS" (5GMM/5GSM mesajları) | "NGAP" (N2 mesajları; şimdilik kural yok)
  mesaj      TS 24.501 mesaj adı, ör. "Registration Request", "Authentication Response", "Security Mode Command",
             "Security Mode Complete", "Registration Accept", "Registration Complete", "Deregistration Request",
             "Deregistration Accept", "Service Request", "UL NAS Transport", "Identity Response"
  yon        "hedefe" = UE -> AMF (UL); "hedeften" = AMF -> UE (DL)
  ue         UE bağlam anahtarı: AMF-UE-NGAP-ID / RAN-UE-NGAP-ID çifti ya da SUPI; aynı UE için koşum boyunca SABİT
  es         gNB kimliği (NGAP eşi)
  sonuc      yalnız "hedefe" mesajlarda; AMF'in mesajı İŞLEYİP İŞLEMEDİĞİ:
               "kabul"     AMF beklenen sonraki adımı attı (ör. Registration Request -> Authentication Request/Identity
                           Request/Registration Accept; Authentication Response -> Security Mode Command;
                           Security Mode Complete -> Registration Accept; UL NAS Transport -> SMF'e iletim/yanıt)
               "red"       AMF ret mesajı gönderdi (Registration Reject, Authentication Reject, Service Reject, ...)
               "yanitsiz"  AMF zaman aşımı içinde hiçbir şey göndermedi (mesaj atıldı)
               null        adaptör karar veremedi (kurallar bu olayı 'kabul' saymaz)
  ie (NAS alanları):
    guvenlik_basligi  int, TS 24.501 güvenlik başlığı türü (0 = düz NAS, 1..4 korumalı)
    nas_count         int, çözülmüş 24 bit UL NAS COUNT (NAS OVERFLOW || NAS SQN); yalnız korumalı mesajlarda
    ngksi             int, mesajın ait olduğu güvenlik bağlamı (ngKSI)
    nia, nea          Security Mode Command'da seçilen algoritmalar: "NIA0".."NIA3", "NEA0".."NEA3"
    acil              bool, acil kayıt / acil PDU oturumu bağlamı
    guvenlik_baglami  Registration Request için: "dogrulandi" = AMF mevcut güvenlik bağlamıyla bütünlüğü doğruladı
                      (yeniden kimlik doğrulamasız kayıt meşrudur); "yok" / "dogrulanamadi"
  kaynak     ham kayıttaki yer (pcap çerçeve no, günlük satırı) — kanıt bağlantısı

Mantık kapısı (kapi.mantik_kapisi) NAS için de aynıdır: AMF labı `calistir(senaryo) -> olay listesi` sağlarsa ihlal taze
süreçte 2/2 tekrarlanınca "bulundu" denir. PFCP için hazır bağlantı kapi.pfcp_degerlendir'dir; NAS için
nas_degerlendir aşağıda.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Protocol

from .motor import Kahin, Sonuc
from .olay import Olay, jsonl_dosya_oku

NAS_ALANLARI = ("guvenlik_basligi", "nas_count", "ngksi", "nia", "nea", "acil", "guvenlik_baglami")


class NGAPNASAdaptor(Protocol):
    """AMF labının uygulayacağı arayüz."""

    def senaryo_kos(self, senaryo: Any) -> list[Olay]:
        """Senaryoyu TAZE AMF sürecine karşı koşar; gözlenen NAS/NGAP olaylarını sırayla döndürür."""
        ...


def nas_degerlendir(kahin: Kahin, olaylar: Iterable[Olay]) -> Sonuc:
    return kahin.degerlendir(olaylar)


def nas_jsonl_degerlendir(kahin: Kahin, yol: str) -> Sonuc:
    return kahin.degerlendir(jsonl_dosya_oku(yol))


def nas_mantik_kapisi(adaptor: NGAPNASAdaptor | Callable[[Any], list[Olay]], senaryo: Any, kahin: Kahin,
                      tekrar: int = 2) -> dict[str, Any]:
    """NAS senaryosu için K1m: ilk koşum + `tekrar` taze koşum; ortak ihlal imzası varsa "bulundu"."""
    kos = adaptor.senaryo_kos if hasattr(adaptor, "senaryo_kos") else adaptor
    s0 = kahin.degerlendir(kos(senaryo))
    if not s0.ihlaller:
        return {"tur": "mantik", "karar": "ihlal-yok", "ilk": s0.sozluk()}
    ortak = set(s0.imzalar)
    tekrarlar = []
    for _ in range(max(1, tekrar)):
        s = kahin.degerlendir(kos(senaryo))
        tekrarlar.append(sorted(s.imzalar))
        ortak &= s.imzalar
    return {"tur": "mantik", "karar": "bulundu" if ortak else "elendi:K1m", "ilk": s0.sozluk(), "tekrarlar": tekrarlar,
            "ihlaller": [i.sozluk() for i in s0.ihlaller if i.imza in ortak]}
