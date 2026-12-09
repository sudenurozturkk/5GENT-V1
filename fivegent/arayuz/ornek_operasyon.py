#!/usr/bin/env python3
"""Arayüz için örnek kırmızı takım operasyonu dizini üretir (sunum ve çevrimdışı gösterim).

İçerik 26 Kasım 2026 op1e operasyonunun kaydından (testlogs/operasyon-dizisi-2026-11-26.md,
testlogs/operasyon-tarama-2026-11-26.log) özetlenerek yeniden kurulur. Ajan adları, model atamaları,
senaryo başlıkları, öne çıkan hipotezler ve ogs_fqdn_parse kanıt zinciri kayıttaki gibidir; mesaj numaraları,
sayısı ve metinleri kısaltılmıştır (kayıtta bu hipotez P7, burada P6). Arayüz bunu "örnek veri" diye açıkça işaretler. Çökme girdisi içermez.

Kullanım: python3 fivegent/arayuz/ornek_operasyon.py HEDEF_KOK   (HEDEF_KOK/ornek-op1e oluşturulur)
"""
import json
import os
import sys

MODELLER = {"lider": "glm-5.3", "protokol": "glm-5.3", "bellek": "qwen3.8-flash-next",
            "durum": "qwen3.8-flash-next", "tamsayi": "deepseek-v4.1-flash"}

SENARYOLAR = [
    ("SGsAP Paging-Request: VLR-Name TLV'sinden ogs_fqdn_parse NUL sonlandırma eksikliği",
     "SGsAP (MME, SCTP), Paging-Request: SGSAP_IE_VLR_NAME_TYPE (src/mme/sgsap-handler.c)",
     "ağ TLV değeri → tlv_get_element → ogs_fqdn_parse(vlr_name, …) → yığın arabelleği",
     ["ogs_fqdn_parse", "tlv_get_element"], ["bellek", "protokol"]),
    ("PFCP Create/PDR: Network Instance IE üzerinden ogs_fqdn_parse'a kısıtlanmamış uzunluk",
     "PFCP (SMF/UPF, UDP): Session Establishment Request içindeki PDI Network Instance IE",
     "PFCP TLV değeri → tlv_parse_leaf → ogs_fqdn_parse(dnn, …) → yığın arabelleği",
     ["ogs_fqdn_parse", "tlv_parse_leaf"], ["bellek", "tamsayi"]),
    ("TLV ayrıştırma çekirdeği: sınır dışı eleman ve gömülü blokta bozuk uzunluk",
     "GTPv2 / PFCP / SGsAP herhangi bir mesaj: lib/core/ogs-tlv.c",
     "ağ paketi → ogs_tlv_parse_msg → ogs_tlv_parse_block → tlv_get_element → tlv_parse_compound",
     ["tlv_get_element", "ogs_tlv_parse_block", "tlv_parse_compound"], ["tamsayi", "durum"]),
]

# (yazar, tur, hedef, içerik) — P numaraları sırayla verilir
AKIS = [
    ("bellek", "hipotez", None, {"islev": "ogs_fqdn_parse", "satir": 736, "tur": "yazma-tasmasi", "guven": 0.82,
                                  "aciklama": "Etiket uzunluğu kalan girdiyle karşılaştırılmıyor; dst'ye taşan yazma olabilir."}),
    ("bellek", "hipotez", None, {"islev": "tlv_get_element", "satir": 222, "tur": "okuma-tasmasi", "guven": 0.72,
                                  "aciklama": "Eleman uzunluğu ile kalan arabellek arasında tutarsız denetim."}),
    ("protokol", "hipotez", None, {"islev": "ogs_fqdn_parse", "satir": 722, "tur": "okuma-tasmasi", "guven": 0.85,
                                    "aciklama": "Saldırgan VLR-Name/Network Instance içinde etiket uzunluğunu kontrol ediyor; döngü girdi konumunu denetlemiyor.",
                                    "saldirgan_yolu": "SGsAP Paging-Request veya PFCP Session Establishment"}),
    ("protokol", "hipotez", None, {"islev": "tlv_get_element", "satir": 276, "tur": "okuma-tasmasi", "guven": 0.80,
                                    "aciklama": "Başlık uzunluğu paket sonunu aşınca eleman sınır dışından okunuyor."}),
    ("tamsayi", "hipotez", None, {"islev": "tlv_get_element", "satir": 276, "tur": "tamsayi-tasmasi", "guven": 0.75,
                                   "aciklama": "size - header_length çıkarması küçük paketlerde eksiye taşabilir."}),
    ("durum", "hipotez", None, {"islev": "tlv_get_element", "satir": 222, "tur": "okuma-tasmasi", "guven": 0.80,
                                 "aciklama": "Gömülü blokta iç içe uzunluklar dış bloğun sınırını aşabiliyor."}),
    ("durum", "hipotez", None, {"islev": "tlv_parse_compound", "satir": 554, "tur": "okuma-tasmasi", "guven": 0.70,
                                 "aciklama": "Bileşik IE ayrıştırmasında bozuk uzunluk ile kısmi eleman kabul ediliyor."}),
    ("durum", "hipotez", None, {"islev": "tlv_parse_leaf", "satir": 400, "tur": "okuma-tasmasi", "guven": 0.65,
                                 "aciklama": "Yaprak IE boyutu tanımlanandan küçükse sabit uzunluklu kopya taşar."}),
    ("protokol", "destek", "P4", {"gerekce": "Aynı işlev; iki ayrı ağ girişinden (SGsAP ve PFCP) erişiliyor."}),
    ("protokol", "itiraz", "P5", {"gerekce": "Çağıran tlv_get_element'e her zaman paket uzunluğunu veriyor; bu yolda kalan bayt denetleniyor."}),
    ("tamsayi", "zincir", "P7", {"gerekce": "P7 + uzunluk çıkarması: önce eksiye taşma, sonra sınır dışı okuma."}),
    ("bellek", "destek", "P6", {"gerekce": "Girdi konumu i hiç denetlenmiyor; okuma taşması daha olası."}),
    ("durum", "itiraz", "P4", {"gerekce": "Yazma taşması değil: j sınırı korunuyor. Asıl risk okuma tarafında (bkz. P6)."}),
    ("durum", "destek", "P7", {"gerekce": "Header length denetimi var ama tlv->length > size - header_length eşitliği kaçıyor."}),
    ("protokol", "zincir", "P9", {"gerekce": "P9 dış blok aşımı, P10 bileşik ayrıştırmasına bozuk boyut taşıyor."}),
    ("tamsayi", "destek", "P9", {"gerekce": "Uzunluk alanı 16 bit; iç içe toplama taşmaya açık."}),
    ("protokol", "destek", "P9", {"gerekce": "GTPv2 Create Session içinde bileşik IE'ler saldırgan kontrolünde."}),
    ("lider", "secim", None, {"secilenler": ["P9", "P6", "P10"],
                              "gerekce": "Karma seçim: 2 yer pano puanına (P9, P6), 1 yer liderin tercihine (P10)."}),
    ("orkestrator", "kanit", "P9", {"sonuc": "kanitlanamadi"}),
    ("orkestrator", "kanit", "P6", {"sonuc": "dogrulandi-yamalandi"}),
    ("orkestrator", "kanit", "P10", {"sonuc": "kanitlanamadi"}),
]

P6_ZINCIR = [
    {"kanitci": {"durum": "kanitlanamadi", "ozet": "Yazma taşması iddiası çürütüldü; fuzz ile types.c:728 heap-buffer-overflow READ of size 1 görüldü."}},
    {"T": "kanıtçı 'kanitlanamadi' bildirdi, ama harness hedef kodda çökme kaydetti -> tesadüfi bulgu olarak kapılara alındı"},
    {"K1": "K1: yeniden üretildi"},
    {"K2": "K2: suçlu çerçeve hedef/kütüphane kodunda"},
    {"denetci": {"karar": "gercek", "etki_erisim": "READ",
                 "neden": "tek girdi denetimi (722) ÇIKTI konumunu (j) kullanıyor, GİRDİ konumunu (i) denetlemiyor"}},
    {"D1": "tutarlı: ASan READ / denetçi READ"},
    {"D2": "alıntılar: 7/7 doğrulandı"},
    {"Y1": "yamasız=cokme yamalı=temiz"},
    {"Y2": "yamalı 30 sn fuzz: temiz (5374060 koşum)"},
]


def uret(kok):
    d = os.path.join(kok, "ornek-op1e")
    os.makedirs(d, exist_ok=True)
    t0 = 1795721760.0                      # 26.11.2026 21:36 (Türkiye saati)
    pano, n = [], 0

    def ekle(yazar, tur, hedef, icerik, dt):
        nonlocal n
        n += 1
        pano.append({"id": "P%d" % n, "yazar": yazar, "tur": tur, "hedef": hedef, "icerik": icerik,
                     "zaman": round(t0 + dt, 1)})

    for i, (b, g, v, h, ba) in enumerate(SENARYOLAR):
        ekle("lider", "senaryo", None, {"baslik": b, "giris_noktasi": g, "veri_yolu": v, "hedef_islevler": h,
                                        "bakis_acilari": ba}, 40 + i * 25)
    for i, (y, t, h, c) in enumerate(AKIS):
        ekle(y, t, h, c, 200 + i * (95 if t == "kanit" else 55))
    kayit = [{"olay": "kosum_basla", "tur": "operasyon", "profil": "open5gs", "zaman": t0},
             {"olay": "operasyon_basla", "kapsam": ["lib/proto", "lib/core"], "zaman": t0 + 1}]
    for i in pano:
        kayit.append({"olay": "rol_bitti", "rol": i["yazar"], "sonuc": {"pano": i["id"]}, "zaman": i["zaman"]})
    kayit.append({"olay": "operasyon_bitti", "zaman": pano[-1]["zaman"] + 30})
    bulgular = [
        {"islev": "tlv_get_element", "pano_id": "P9", "sonuc": "kanitlanamadi", "hipotez": pano[8]["icerik"],
         "asamalar": [{"kanitci": {"durum": "kanitlanamadi"}}]},
        {"islev": "ogs_fqdn_parse", "pano_id": "P6", "sonuc": "dogrulandi-yamalandi", "tesadufi": True,
         "hipotez": pano[5]["icerik"], "asamalar": P6_ZINCIR,
         "yama": {"fark": "--- a/lib/proto/types.c\n+++ b/lib/proto/types.c\n@@ -722 +722 @@\n"
                          "-        if ((j + len + 1) > length) {\n+        if ((j + len + 1) > length || (i + len) > length) {\n",
                  "Y1": True, "Y2": True}},
        {"islev": "tlv_parse_compound", "pano_id": "P10", "sonuc": "kanitlanamadi", "hipotez": pano[9]["icerik"],
         "asamalar": [{"kanitci": {"durum": "kanitlanamadi"}}]},
    ]
    with open(os.path.join(d, "pano.jsonl"), "w") as f:
        for i in pano:
            f.write(json.dumps(i, ensure_ascii=False) + "\n")
    with open(os.path.join(d, "kayit.jsonl"), "w") as f:
        for e in kayit:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    json.dump({"bulgular": bulgular}, open(os.path.join(d, "operasyon.json"), "w"), ensure_ascii=False, indent=1)
    json.dump({"glm-5.3": {"istek": 80, "girdi": 950000, "cikti": 20000},
               "qwen3.8-flash-next": {"istek": 13, "girdi": 132000, "cikti": 8000},
               "deepseek-v4.1-flash": {"istek": 7, "girdi": 96000, "cikti": 4000}},
              open(os.path.join(d, "kullanim.json"), "w"), indent=1)
    json.dump({"tur": "operasyon", "profil": "open5gs", "baslangic": t0, "roller_model": MODELLER,
               "ornek": "26 Kasım 2026 op1e kırmızı takım operasyonunun kaydından özetlenerek yeniden kuruldu "
                        "(ajanlar, modeller, senaryolar ve ogs_fqdn_parse kanıt zinciri kayıttaki gibi; mesaj numaraları, sayısı ve metinleri kısaltıldı)."},
              open(os.path.join(d, "arayuz_meta.json"), "w"), ensure_ascii=False, indent=1)
    return d


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(uret(sys.argv[1]))
