"""PGW-C (SMF, 4G) desen kataloğu (modelsiz): gtpc_katalog'un hata sınıflarını SMF'nin üç yüzeyine uygular.
  S5/S8-C istekleri (sahte SGW-C -> SMF)            — dolaşımda başka operatörden gelebilir; en yüksek önem
  SMF'nin S5 isteklerine yanıtlar (CBReq/UBReq/DBReq) — aynı güven sınırı
  Gx yanıtları ve RAR (sahte PCRF -> SMF)           — operatörün kendi düğümü; daha düşük önem
Her vaka: {"ad", "sinif", "dizi", "secenek"}; secenek PgwcLab.dizi_calistir'e geçer.
Kullanım: python3 -m fivegent.lab.pgwc_katalog --smf .../open5gs-smfd --cikti sonuc.jsonl
"""
import argparse
import os

from . import diameter as d
from . import gtpv1 as g1
from .gtpc_katalog import calistir, mutasyonlar

CSR = {"yon": "s5", "sablon": "s5_create_session_request"}
RAR_KUR = {"yon": "pcrf", "rar": [d.kural_kurulumu()], "bekle_yanit": 2.0}
RAR_GUNCELLE = {"yon": "pcrf", "rar": [d.kural_kurulumu(qci=2, gbr=128000)], "bekle_yanit": 2.0}
RAR_KALDIR = {"yon": "pcrf", "rar": [d.kural_kaldirma()], "bekle_yanit": 2.0}
S5_HEDEF = {"s5_create_session_request": [], "s5_modify_bearer_request": [CSR], "s5_delete_session_request": [CSR],
            "bearer_resource_command": [CSR], "modify_bearer_command": [CSR], "delete_bearer_command": [CSR, RAR_KUR]}
SGW_YANIT = {"s5_create_bearer_response": [CSR, RAR_KUR], "s5_update_bearer_response": [CSR, RAR_KUR, RAR_GUNCELLE],
             "s5_delete_bearer_response": [CSR, RAR_KUR, RAR_KALDIR]}


def _gx_cca_mutasyonlari():
    a = d.avp
    yield "eksik-alan", "CCA-I Result-Code yok", [{"tur": 1, "islem": "sil", "kod": d.RESULT_CODE}]
    yield "eksik-alan", "CCA-I CC-Request-Type yok", [{"tur": 1, "islem": "sil", "kod": d.CC_REQ_TYPE}]
    yield "eksik-alan", "CCA-I Session-Id yok", [{"tur": 1, "islem": "sil", "kod": d.SESSION_ID}]
    yield "eksik-alan", "CCA-I QoS-Information yok", [{"tur": 1, "islem": "sil", "kod": d.QOS_INFO}]
    yield "eksik-alan", "CCA-I Default-EPS-Bearer-QoS yok", [{"tur": 1, "islem": "sil", "kod": d.DEF_EPS_QOS}]
    for rc in (0, 1001, 3002, 4001, 5001, 5012, 0xFFFFFFFF):
        yield "gecersiz-deger", "CCA-I Result-Code=%d" % rc, [{"tur": 1, "islem": "degistir", "kod": d.RESULT_CODE,
                                                              "veri": a(d.RESULT_CODE, rc)}]
    for tur in (0, 2, 3, 4, 99):
        yield "gecersiz-deger", "CCA-I CC-Request-Type=%d" % tur, [{"tur": 1, "islem": "degistir", "kod": d.CC_REQ_TYPE,
                                                                   "veri": a(d.CC_REQ_TYPE, tur)}]
    for qci in (0, 1, 5, 10, 79, 128, 255, 0xFFFFFFFF):
        yield "gecersiz-deger", "CCA-I QCI=%d" % qci, [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS, "veri": a(
            d.DEF_EPS_QOS, [a(d.QCI, qci), a(d.ARP, [a(d.PRIO, 8), a(d.PRE_CAP, 1), a(d.PRE_VUL, 1)])])}]
    for pl in (0, 16, 255):
        yield "gecersiz-deger", "CCA-I ARP öncelik=%d" % pl, [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS, "veri": a(
            d.DEF_EPS_QOS, [a(d.QCI, 9), a(d.ARP, [a(d.PRIO, pl)])])}]
    yield "eksik-alan", "CCA-I ARP boş grup", [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS,
                                                "veri": a(d.DEF_EPS_QOS, [a(d.QCI, 9), a(d.ARP, [])])}]
    yield "eksik-alan", "CCA-I Default-EPS-Bearer-QoS boş grup", [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS,
                                                                   "veri": a(d.DEF_EPS_QOS, [])}]
    yield "gecersiz-deger", "CCA-I APN-AMBR 0", [{"tur": 1, "islem": "degistir", "kod": d.QOS_INFO,
                                                   "veri": a(d.QOS_INFO, [a(d.APN_AMBR_UL, 0), a(d.APN_AMBR_DL, 0)])}]
    yield "kaynak-tuketimi", "CCA-I QoS-Information 20 kez", [{"tur": 1, "islem": "cogalt", "kod": d.QOS_INFO, "adet": 20}]
    yield "bozuk-alan", "CCA-I QCI 2 bayt", [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS, "veri": a(
        d.DEF_EPS_QOS, [a(d.QCI, b"\x00\x09")])}]
    yield "bozuk-alan", "CCA-I Result-Code 0 bayt", [{"tur": 1, "islem": "degistir", "kod": d.RESULT_CODE,
                                                      "veri": a(d.RESULT_CODE, b"")}]
    yield "bozuk-alan", "CCA-I Vendor-Id 0 ile QCI", [{"tur": 1, "islem": "degistir", "kod": d.DEF_EPS_QOS, "veri": a(
        d.DEF_EPS_QOS, [a(d.QCI, 9, vendor=0)])}]
    # kural kurulumu CCA-I içinde (oturum açılırken adanmış taşıyıcı)
    yield "gecersiz-durum", "CCA-I içinde kural kurulumu", [{"tur": 1, "islem": "ekle", "veri": d.kural_kurulumu()}]
    yield "kaynak-tuketimi", "CCA-I içinde 20 kural", [{"tur": 1, "islem": "ekle", "veri": d.kural_kurulumu("r%d" % i)}
                                                       for i in range(20)]
    for rc in (5002, 0):
        yield "gecersiz-deger", "CCA-T Result-Code=%d" % rc, [{"tur": 3, "islem": "degistir", "kod": d.RESULT_CODE,
                                                              "veri": d.avp(d.RESULT_CODE, rc)}]
    yield "eksik-alan", "CCA-T Session-Id yok", [{"tur": 3, "islem": "sil", "kod": d.SESSION_ID}]


def _rar_kurallari():
    """(sinif, etiket, [AVP]) — RAR içine konacak kural varyantları."""
    k = d.kural_kurulumu
    yield "eksik-alan", "Flow-Direction yok", [k(yon=None)]
    for yon in (0, 4, 0x7FFFFFFF):
        yield "gecersiz-deger", "Flow-Direction=%d" % yon, [k(yon=yon)]
    for qci in (0, 5, 9, 255):
        yield "gecersiz-deger", "kural QCI=%d" % qci, [k(qci=qci)]
    yield "gecersiz-deger", "GBR 0 ile GBR QCI", [k(qci=1, gbr=0)]
    for fd in ("", "permit out ip from any to any", "permit in ip from assigned to any", "deny out ip from any to assigned",
               "permit out 17 from 2001:db8::1 to assigned", "permit out 17 from 10.0.0.1 999999 to assigned 1-65535",
               "permit out 300 from any to assigned", "permit out ip from 10.0.0.0/33 to assigned",
               "permit out ip from any to assigned " + "x" * 300, "permit"):
        yield "bozuk-alan", "akış tanımı %r" % fd[:40], [k(akis=(fd,))]
    yield "kaynak-tuketimi", "kuralda 20 akış", [k(akis=tuple("permit out 17 from 10.0.0.%d to assigned" % i for i in range(20)))]
    yield "kaynak-tuketimi", "RAR'da 20 kural", [k("r%d" % i) for i in range(20)]
    yield "kaynak-tuketimi", "RAR'da 20 kural, aynı ad", [k("r1") for _ in range(20)]
    yield "gecersiz-basvuru", "olmayan kuralı kaldır", [d.kural_kaldirma("yok")]
    yield "gecersiz-durum", "aynı kuralı iki kez kur", [k(), k()]
    yield "gecersiz-durum", "kur ve aynı RAR'da kaldır", [k(), d.kural_kaldirma()]
    yield "eksik-alan", "boş Charging-Rule-Install", [d.avp(d.CR_INSTALL, [])]
    yield "eksik-alan", "adsız kural tanımı", [d.avp(d.CR_INSTALL, [d.avp(d.CR_DEF, [d.avp(d.QOS_INFO, [d.avp(d.QCI, 1)])])])]
    yield "eksik-alan", "QoS'suz kural", [d.avp(d.CR_INSTALL, [d.avp(d.CR_DEF, [d.avp(d.CR_NAME, "r1"), d.avp(
        d.FLOW_INFO, [d.avp(d.FLOW_DESC, "permit out 17 from 10.9.9.9 to assigned", vendor=d.VENDOR_3GPP), d.avp(d.FLOW_DIR, 3)])])])]


CPC = {"yon": "gn", "sablon": "create_pdp_context_request"}
GN_HEDEF = {"create_pdp_context_request": [], "update_pdp_context_request": [CPC], "delete_pdp_context_request": [CPC]}
GN_DEGER = {"imsi": ["", "ff" * 8, "00"], "nsapi": ["00", "0f", "ff"], "selection_mode": ["ff"], "end_user_address": [
    "", "f1", "f157", "f18d", "0121", "f12100000000", "f18d" + "00" * 20], "apn": ["", "00", "ff696e7465726e6574", "08696e74"],
    "gsn_address": ["", "7f", "7f000001ff", "20010db8000000000000000000000001", "00" * 40], "msisdn": ["", "91", "91" + "ff" * 20],
    "qos_profile": ["", "08", "081b921f", "08" + "00" * 11, "08" + "ff" * 11, "08" + "ff" * 20, "08" + "00" * 12],
    "uli": ["", "00", "ff00f110000100", "0200f11000010001", "01" + "00" * 7, "0000f1100001"], "pco": ["", "80", "80ffff"],
    "rat_type": ["", "ff"], "charging_characteristics": ["ffff"], "imei": ["", "ff" * 8], "ms_time_zone": ["", "ffff"],
    "rai": ["ffffffffffff"], "teid_c": ["00000000"], "teid_data_i": ["00000000"], "teardown_ind": ["00", "ff"],
    "common_flags": ["ff"], "apn_ambr": ["", "00"]}


def gn_mutasyonlari(sablon_ad):
    for ad, sira in g1.ie_adlari(sablon_ad):
        y = ad + ("#%d" % sira if sira else "")
        tlv = g1.IE[ad] >= 128
        yield "eksik-alan", "sil " + y, [{"islem": "sil", "ie": ad, "sira": sira}]
        if tlv:
            yield "bozuk-alan", "boş " + y, [{"islem": "deger", "ie": ad, "sira": sira, "hex": ""}]
            yield "bozuk-alan", "uzunluk fazla " + y, [{"islem": "uzunluk_boz", "ie": ad, "sira": sira, "uzunluk": 400}]
        else:
            yield "bozuk-alan", "kısa TV " + y, [{"islem": "deger", "ie": ad, "sira": sira, "hex": ""}]
        for h in GN_DEGER.get(ad, []):
            if h == "" and tlv:
                continue
            et = h if len(h) <= 16 else "%s…(%d bayt)" % (h[:12], len(h) // 2)
            yield "gecersiz-deger", "%s=%s" % (y, et or "boş"), [{"islem": "deger", "ie": ad, "sira": sira, "hex": h}]
        yield "kaynak-tuketimi", "2x " + y, [{"islem": "cogalt", "ie": ad, "sira": sira, "tekrar": 2}]
        if tlv:
            yield "kaynak-tuketimi", "20x " + y, [{"islem": "cogalt", "ie": ad, "sira": sira, "tekrar": 20}]
    yield "bozuk-alan", "bilinmeyen TLV IE", [{"islem": "ekle", "tip": "250", "hex": "00" * 4}]


def katalog(siniflar=None):
    vakalar = []

    def ekle(ad, sinif, dizi, **secenek):
        if siniflar and sinif not in siniflar:
            return
        vakalar.append({"ad": ad, "sinif": sinif, "dizi": dizi, "secenek": secenek})

    for hedef, on in S5_HEDEF.items():
        for sinif, et, m in mutasyonlar(hedef):
            ekle("S5 %s: %s" % (hedef, et), sinif, on + [{"yon": "s5", "sablon": hedef, "mutasyon": m}, {"bekle": 0.5}])
    for yanit, on in SGW_YANIT.items():
        for sinif, et, m in mutasyonlar(yanit):
            ekle("S5 yanıt %s: %s" % (yanit, et), sinif, on + [{"bekle": 0.5}], sgw_mutasyon={yanit: m})
    for sinif, et, m in _gx_cca_mutasyonlari():
        on = [CSR, {"yon": "s5", "sablon": "s5_delete_session_request"}] if "CCA-T" in et else [CSR]
        ekle("Gx %s" % et, sinif, on + [{"bekle": 0.5}], cca_mutasyon=m)
    for sinif, et, avpler in _rar_kurallari():
        ekle("Gx RAR %s" % et, sinif, [CSR, {"yon": "pcrf", "rar": avpler, "bekle_yanit": 2.0}])
    # geçersiz başvuru / durum
    for hedef, on in S5_HEDEF.items():
        if not on:
            continue
        ekle("S5 %s: bilinmeyen TEID" % hedef, "gecersiz-basvuru", on + [{"yon": "s5", "sablon": hedef, "teid": 0x7abcdef}])
        ekle("S5 %s: olmayan EBI" % hedef, "gecersiz-basvuru", on + [{"yon": "s5", "sablon": hedef, "parametre": {"ebi": 9}}])
        ekle("S5 %s: oturum kurulmadan" % hedef, "gecersiz-durum", [{"yon": "s5", "sablon": hedef, "teid": 1}])
    ekle("S5 DSR iki kez", "gecersiz-durum", [CSR, {"yon": "s5", "sablon": "s5_delete_session_request"},
                                                {"yon": "s5", "sablon": "s5_delete_session_request"}])
    ekle("S5 CSR aynı IMSI iki kez", "gecersiz-durum", [CSR, CSR, {"yon": "s5", "sablon": "s5_modify_bearer_request"}])
    ekle("S5 CSR, PCRF yanıtsız, ardından DSR", "gecersiz-durum",
         [CSR, {"yon": "s5", "sablon": "s5_delete_session_request"}, {"bekle": 1}], pcrf_sessiz=True)
    ekle("S5 CBReq yanıtsız, ardından DSR", "gecersiz-durum",
         [CSR, RAR_KUR, {"yon": "s5", "sablon": "s5_delete_session_request"}, {"bekle": 1}],
         sgw_sessiz={"create_bearer_request": True})
    ekle("S5 istenmemiş Create Bearer Response", "gecersiz-durum", [CSR, {"yon": "s5", "sablon": "s5_create_bearer_response"}])
    ekle("S5 istenmemiş Delete Bearer Response", "gecersiz-durum", [CSR, {"yon": "s5", "sablon": "s5_delete_bearer_response"}])
    ekle("Gx RAR, oturum silindikten sonra", "gecersiz-durum",
         [CSR, {"yon": "s5", "sablon": "s5_delete_session_request"}, RAR_KUR])
    ekle("UP Session Report, oturum açıkken", "gecersiz-durum", [CSR, {"yon": "up", "rapor": True}])
    ekle("S5 40 farklı IMSI ile CSR", "kaynak-tuketimi",
         [{"yon": "s5", "sablon": "s5_create_session_request", "parametre": {"imsi": "0010100000%05d" % i, "sgw_c_teid": 0x5000 + i}}
          for i in range(40)], bekle=0.4)
    # Gn/Gp (GTPv1-C, SGSN -> GGSN)
    for hedef, on in GN_HEDEF.items():
        for sinif, et, m in gn_mutasyonlari(hedef):
            ekle("Gn %s: %s" % (hedef, et), sinif, on + [{"yon": "gn", "sablon": hedef, "mutasyon": m}, {"bekle": 0.5}])
        if on:
            ekle("Gn %s: bilinmeyen TEID" % hedef, "gecersiz-basvuru", on + [{"yon": "gn", "sablon": hedef, "teid": 0x7abcdef}])
            ekle("Gn %s: olmayan NSAPI" % hedef, "gecersiz-basvuru", on + [{"yon": "gn", "sablon": hedef, "parametre": {"nsapi": 9}}])
            ekle("Gn %s: oturum kurulmadan" % hedef, "gecersiz-durum", [{"yon": "gn", "sablon": hedef, "teid": 1}])
    ekle("Gn Delete PDP iki kez", "gecersiz-durum", [CPC, {"yon": "gn", "sablon": "delete_pdp_context_request"},
                                                       {"yon": "gn", "sablon": "delete_pdp_context_request"}])
    ekle("Gn Create PDP aynı IMSI iki kez", "gecersiz-durum", [CPC, CPC, {"yon": "gn", "sablon": "update_pdp_context_request"}])
    ekle("Gn Create PDP, ardından aynı IMSI ile S5 CSR", "gecersiz-durum",
         [CPC, {"yon": "s5", "sablon": "s5_create_session_request", "parametre": {"imsi": g1.VARSAYILAN["imsi"]}},
          {"yon": "gn", "sablon": "update_pdp_context_request"}])
    ekle("S5 CSR, ardından aynı IMSI ile Gn Create PDP", "gecersiz-durum",
         [{"yon": "s5", "sablon": "s5_create_session_request", "parametre": {"imsi": g1.VARSAYILAN["imsi"]}}, CPC,
          {"yon": "s5", "sablon": "s5_modify_bearer_request"}])
    ekle("Gn Create PDP, PCRF yanıtsız, ardından Delete", "gecersiz-durum",
         [CPC, {"yon": "gn", "sablon": "delete_pdp_context_request"}, {"bekle": 1}], pcrf_sessiz=True)
    ekle("Gn Create PDP, ardından RAR kural kurulumu", "gecersiz-durum", [CPC, RAR_KUR])
    for n in (8, 11, 12, 20):
        ekle("Gn başlık %d bayt" % n, "bozuk-alan", [CPC, {"yon": "gn", "sablon": "update_pdp_context_request", "kes": n}])
    for n in (4, 7, 8, 11):
        ekle("S5 başlık %d bayt" % n, "bozuk-alan", [CSR, {"yon": "s5", "sablon": "s5_modify_bearer_request", "kes": n}])
    return vakalar


def main():
    from .pgwc_lab import PgwcLab
    a = argparse.ArgumentParser()
    a.add_argument("--smf", required=True)
    a.add_argument("--dizin", default="/tmp/pgwc-lab")
    a.add_argument("--cikti", default="pgwc_katalog.jsonl")
    a.add_argument("--sinif", action="append")
    a.add_argument("--bas", type=int, default=0)
    a.add_argument("--en-cok", type=int)
    a.add_argument("--listele", action="store_true")
    a.add_argument("--bellek", action="store_true", help="bellek şişirme kapısı (sanitizer'sız derleme gerekir)")
    a.add_argument("--bellek-tur", type=int, default=4)
    a.add_argument("--adres", nargs=4, metavar=("SMF", "SGW", "UPF", "PCRF"),
                   default=["127.0.0.64", "127.0.0.63", "127.0.0.67", "127.0.0.69"])
    o = a.parse_args()
    v = katalog(o.sinif)
    if o.listele:
        from collections import Counter
        print(len(v), Counter(x["sinif"] for x in v))
        return
    smf, sgw, upf, pcrf = o.adres
    if sgw != "127.0.0.63":
        for x in v:
            x["secenek"] = dict(x["secenek"], parametre=dict({"sgw_ip": sgw, "sgsn_ip": sgw}, **(x["secenek"].get("parametre") or {})))
    lab = PgwcLab(o.smf, os.path.abspath(o.dizin), smf=smf, sgw=sgw, upf=upf, pcrf=pcrf)
    if o.bellek:
        print(bellek_calistir(lab, v[o.bas:], o.cikti, o.en_cok, o.bas, o.bellek_tur))
        return
    print(calistir(lab, v[o.bas:], o.cikti, o.en_cok, o.bas))


def bellek_calistir(lab, vakalar, cikti, en_cok=None, bas=0, tur=4):
    """Her vaka için SMF'de bellek şişirme kapısı (aynı süreçte `tur` tekrar)."""
    import json

    from .gtpc_katalog import _json
    sayac = {}
    with open(cikti, "a") as f:
        for i, v in enumerate(vakalar[:en_cok]):
            r = lab.bellek_kapisi(v["dizi"], n=tur, **dict(v["secenek"]))
            sayac[r["karar"]] = sayac.get(r["karar"], 0) + 1
            kayit = {"no": i + bas, "ad": v["ad"], "sinif": v["sinif"], **r}
            if r["karar"] == "bulundu":
                kayit.update(dizi=v["dizi"], secenek=v["secenek"])
                print("!! bellek", v["ad"], r.get("tur_basina_kb"), "kB/tur", flush=True)
            f.write(json.dumps(kayit, ensure_ascii=False, default=_json) + "\n")
            f.flush()
            if i % 25 == 0:
                print(i, len(vakalar), sayac, flush=True)
    return sayac


if __name__ == "__main__":
    main()
