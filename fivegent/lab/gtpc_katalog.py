"""GTPv2-C desen kataloğu (modelsiz): iFinder'ın hata sınıflarını (eksik alan, bozuk alan, geçersiz değer, geçersiz
başvuru, geçersiz durum, kaynak tüketimi) SGW-C'nin işlediği her mesaja tekdüze uygular.

Her vaka: {"ad", "sinif", "dizi", "secenek"} — secenek GtpcLab.dizi_calistir'e geçer (pgw_mutasyon vb.).
Kullanım: python3 -m fivegent.lab.gtpc_katalog --sgwc .../open5gs-sgwcd --sgwu .../open5gs-sgwud --cikti sonuc.jsonl
"""
import argparse
import json
import os
import time

from . import gtpv2 as g

CSR = {"yon": "s11", "sablon": "create_session_request"}
MBR = {"yon": "s11", "sablon": "modify_bearer_request"}
ON_EK = {  # hedef mesajdan önce kurulacak durum
    "create_session_request": [], "modify_bearer_request": [CSR], "delete_session_request": [CSR, MBR],
    "release_access_bearers_request": [CSR, MBR], "modify_bearer_command": [CSR, MBR], "delete_bearer_command": [CSR, MBR],
    "bearer_resource_command": [CSR, MBR], "create_indirect_forwarding_request": [CSR, MBR],
    "delete_indirect_forwarding_request": [CSR, MBR], "modify_access_bearers_request": [CSR, MBR],
    "create_bearer_request": [CSR, MBR], "update_bearer_request": [CSR, MBR], "delete_bearer_request": [CSR, MBR],
    "downlink_data_notification": [CSR, MBR],
}
S5_HEDEF_ISTEK = ["create_bearer_request", "update_bearer_request", "delete_bearer_request"]
S11_HEDEF = ["create_session_request", "modify_bearer_request", "delete_session_request", "release_access_bearers_request",
             "modify_bearer_command", "delete_bearer_command", "bearer_resource_command", "create_indirect_forwarding_request",
             "modify_access_bearers_request"]
S5_HEDEF_YANIT = {"create_session_response": [CSR], "modify_bearer_response": None, "delete_session_response": [CSR, MBR,
                  {"yon": "s11", "sablon": "delete_session_request"}]}
# değer sınıfı: IE türüne göre sınır ve tanımsız değerler (hex)
DEGERLER = {
    "ebi": ["00", "0f", "ff", "10"], "cause": ["00", "ff00", "4000"], "pdn_type": ["00", "07", "ff"], "rat_type": ["00", "ff"],
    "f_teid": ["0a00000001", "0a", "c00000000100000000", "4a000000010000000000000000000000000000000000",
               "8a00000000" + "7f000001"],
    "paa": ["03", "0200", "01", "0300000000"], "apn": ["ff696e7465726e6574", "00", "08696e74"],
    "bearer_qos": ["ff09", "00" * 22, "ff" * 22], "ambr": ["ffffffffffffffff", "00"], "imsi": ["ff" * 8, "0f", ""],
    "indication": ["ff" * 8, "ff"], "uli": ["ff" + "00" * 20, "18", "80"], "pti": ["00", "ff"],
    "tad": ["ff", "21ff", "2110111012ff"], "bearer_tft": ["ff", "21ff", "2110111012ff", "60"], "charging_id": ["00"],
    "serving_network": ["ff"], "pco": ["80", "80ffff", "8000210aff"], "ue_time_zone": ["ff"], "msisdn": ["", "ff" * 12],
}


def _yollar(ies, onek=()):
    out = []
    for x in ies:
        y = list(onek) + [g.ad_bul(x["tip"]) + ("#%d" % x["ins"] if x.get("ins") else "")]
        out.append((y, x))
        if x.get("alt") is not None:
            out += _yollar(x["alt"], y)
    return out


def mutasyonlar(sablon_ad):
    """(sinif, etiket, [mutasyon]) üret."""
    _, ies = g.sablon(sablon_ad)
    for yol, d in _yollar(ies):
        ad = yol[-1].split("#")[0]
        y = "/".join(yol)
        yield "eksik-alan", "sil " + y, [{"islem": "ie_sil", "yol": yol}]
        yield "bozuk-alan", "boş " + y, [{"islem": "kes", "yol": yol, "n": 0}]
        uz = len(g.ie_kodla(d)) - 4
        if uz > 1:
            yield "bozuk-alan", "1 bayt " + y, [{"islem": "kes", "yol": yol, "n": 1}]
            yield "bozuk-alan", "yarım " + y, [{"islem": "kes", "yol": yol, "n": uz // 2}]
        yield "bozuk-alan", "uzunluk fazla " + y, [{"islem": "uzunluk_boz", "yol": yol, "uzunluk": uz + 40}]
        for h in DEGERLER.get(ad, []):
            yield "gecersiz-deger", "%s=%s" % (y, h[:16]), [{"islem": "ie_deger", "yol": yol, "hex": h}]
        if ad in ("f_teid", "ebi", "bearer_context"):
            yield "gecersiz-deger", "instance 7 " + y, [{"islem": "instance", "yol": yol, "ins": 7}]
        if ad == "bearer_context":
            yield "kaynak-tuketimi", "20x " + y, [{"islem": "cogalt", "yol": yol, "tekrar": 20}]
            yield "eksik-alan", "boş grup " + y, [{"islem": "kes", "yol": yol, "n": 0}]
    if ies:
        yield "bozuk-alan", "bilinmeyen IE", [{"islem": "ie_ekle", "yol": [], "tip": "200", "hex": "00" * 4}]


def katalog(siniflar=None):
    vakalar = []

    def ekle(ad, sinif, dizi, **secenek):
        if siniflar and sinif not in siniflar:
            return
        vakalar.append({"ad": ad, "sinif": sinif, "dizi": dizi, "secenek": secenek})

    for hedef in S11_HEDEF:
        for sinif, et, m in mutasyonlar(hedef):
            ekle("S11 %s: %s" % (hedef, et), sinif, ON_EK[hedef] + [{"yon": "s11", "sablon": hedef, "mutasyon": m}])
    for hedef in S5_HEDEF_ISTEK:
        for sinif, et, m in mutasyonlar(hedef):
            ekle("S5 %s: %s" % (hedef, et), sinif, ON_EK[hedef] + [{"yon": "s5", "sablon": hedef, "mutasyon": m}, {"bekle": 1.0}])
    for yanit, on in S5_HEDEF_YANIT.items():
        if on is None:
            continue
        for sinif, et, m in mutasyonlar(yanit):
            ekle("S5 yanıt %s: %s" % (yanit, et), sinif, on + [{"bekle": 0.5}], pgw_mutasyon={yanit: m})
    for yanit in ("create_bearer_response", "update_bearer_response", "delete_bearer_response"):
        istek = {"create_bearer_response": "create_bearer_request", "update_bearer_response": "update_bearer_request",
                 "delete_bearer_response": "delete_bearer_request"}[yanit]
        for sinif, et, m in mutasyonlar(yanit):
            ekle("S11 yanıt %s: %s" % (yanit, et), sinif, [CSR, MBR, {"yon": "s5", "sablon": istek}, {"bekle": 1.0}],
                 mme_mutasyon={yanit: m})
    # geçersiz başvuru
    for hedef in S11_HEDEF[1:]:
        ekle("S11 %s: TEID 0" % hedef, "gecersiz-basvuru", ON_EK[hedef] + [{"yon": "s11", "sablon": hedef, "teid": 0}])
        ekle("S11 %s: bilinmeyen TEID" % hedef, "gecersiz-basvuru", ON_EK[hedef] + [{"yon": "s11", "sablon": hedef, "teid": 0x7abcdef}])
        ekle("S11 %s: olmayan EBI" % hedef, "gecersiz-basvuru", ON_EK[hedef] + [{"yon": "s11", "sablon": hedef, "parametre": {"ebi": 9}}])
    for hedef in S5_HEDEF_ISTEK:
        ekle("S5 %s: bilinmeyen TEID" % hedef, "gecersiz-basvuru", ON_EK[hedef] + [{"yon": "s5", "sablon": hedef, "teid": 0x7abcdef}, {"bekle": 1}])
        ekle("S5 %s: olmayan EBI" % hedef, "gecersiz-basvuru", ON_EK[hedef] + [{"yon": "s5", "sablon": hedef, "parametre": {"ebi": 9}}, {"bekle": 1}])
    # geçersiz durum
    for hedef in S11_HEDEF[1:]:
        ekle("S11 %s: oturum kurulmadan" % hedef, "gecersiz-durum", [{"yon": "s11", "sablon": hedef, "teid": 1}])
    ekle("S11 DSR iki kez", "gecersiz-durum", [CSR, MBR, {"yon": "s11", "sablon": "delete_session_request"},
                                                 {"yon": "s11", "sablon": "delete_session_request"}])
    ekle("S11 CSR aynı IMSI iki kez", "gecersiz-durum", [CSR, CSR, MBR])
    ekle("S11 CSR, PGW yanıt vermeden DSR", "gecersiz-durum", [CSR, {"yon": "s11", "sablon": "delete_session_request"}],
         pgw_sessiz={"create_session_request": True})
    ekle("S5 yanıtsız oturum, ardından MBR", "gecersiz-durum", [CSR, MBR], pgw_sessiz={"create_session_request": True})
    ekle("S11 istenmemiş Create Bearer Response", "gecersiz-durum", [CSR, MBR, {"yon": "s11", "sablon": "create_bearer_response"}])
    ekle("S11 istenmemiş DDN Ack", "gecersiz-durum", [CSR, MBR, {"yon": "s11", "sablon": "downlink_data_notification_ack"}])
    ekle("S5 istenmemiş Create Session Response", "gecersiz-durum", [{"yon": "s5", "sablon": "create_session_response", "teid": 1}])
    ekle("S5 RAB sonrası Create Bearer", "gecersiz-durum", [CSR, MBR, {"yon": "s11", "sablon": "release_access_bearers_request"},
                                                            {"yon": "s5", "sablon": "create_bearer_request"}, {"bekle": 1.5}])
    ekle("S5 Delete Bearer varsayılan taşıyıcı", "gecersiz-durum", [CSR, MBR, {"yon": "s5", "sablon": "delete_bearer_request"}, {"bekle": 1}])
    # kaynak tüketimi
    ekle("S11 70 farklı IMSI ile CSR", "kaynak-tuketimi",
         [{"yon": "s11", "sablon": "create_session_request", "parametre": {"imsi": "0010100000%05d" % i, "mme_teid": 0x5000 + i}}
          for i in range(40)], bekle=0.4)
    # başlık
    for n in (4, 7, 8, 11):
        ekle("S11 başlık %d bayt" % n, "bozuk-alan", [CSR, {"yon": "s11", "sablon": "modify_bearer_request", "kes": n}])
    ekle("S11 uzunluk alanı büyük", "bozuk-alan", [{"yon": "s11", "ham_hex": "48200fff0000000000000100" + "0100080000" * 2}])
    return vakalar


def _json(o):
    """Kayıtta bayt dizileri (ör. Diameter AVP'leri) onaltılık metin olarak saklanır."""
    if isinstance(o, (bytes, bytearray)):
        return o.hex()
    raise TypeError(type(o).__name__)


def calistir(lab, vakalar, cikti, en_cok=None, bas=0):
    """bas: vakalar listesi katalogun bas'ıncı vakasından başlıyorsa, kayıtlardaki 'no' katalog sırasını korusun diye."""
    sayac = {}
    with open(cikti, "a") as f:
        for i, v in enumerate(vakalar[:en_cok]):
            t = time.time()
            r = lab.dizi_calistir(v["dizi"], taze=True, **v["secenek"])
            d = r.get("durum")
            sayac[d] = sayac.get(d, 0) + 1
            kayit = {"no": i + bas, "ad": v["ad"], "sinif": v["sinif"], "durum": d, "sure": round(time.time() - t, 2)}
            if d in ("cokme", "kilitlenme"):
                kayit.update(olen=r.get("olen"), siniflandirma=r.get("siniflandirma"), ozet=r.get("ozet", "")[-4000:],
                             dizi=v["dizi"], secenek=v["secenek"])
                print("!!", d, v["ad"], (r.get("siniflandirma") or {}).get("imza") if isinstance(r.get("siniflandirma"), dict) else "", flush=True)
            elif d == "baslatilamadi":
                kayit["ayrinti"] = r
            f.write(json.dumps(kayit, ensure_ascii=False, default=_json) + "\n")
            f.flush()
            if i % 25 == 0:
                print(i, len(vakalar), sayac, flush=True)
    lab.durdur()
    return sayac


def bellek_calistir(lab, vakalar, cikti, en_cok=None, bas=0, tur=4):
    """Her vaka için SGW-C ve SGW-U'da bellek şişirme kapısı (aynı süreçte `tur` tekrar)."""
    sayac = {}
    with open(cikti, "a") as f:
        for i, v in enumerate(vakalar[:en_cok]):
            for rol in ("sgwc", "sgwu"):
                r = lab.bellek_kapisi(v["dizi"], n=tur, rol=rol, **v["secenek"])
                sayac[r["karar"]] = sayac.get(r["karar"], 0) + 1
                kayit = {"no": i + bas, "ad": v["ad"], "sinif": v["sinif"], **r}
                if r["karar"] == "bulundu":
                    kayit.update(dizi=v["dizi"], secenek=v["secenek"])
                    print("!! bellek", rol, v["ad"], r.get("tur_basina_kb"), "kB/tur", flush=True)
                f.write(json.dumps(kayit, ensure_ascii=False, default=_json) + "\n")
                f.flush()
    return sayac


def main():
    from .gtpc_lab import GtpcLab
    a = argparse.ArgumentParser()
    a.add_argument("--sgwc", required=True)
    a.add_argument("--sgwu", required=True)
    a.add_argument("--dizin", default="/tmp/gtpc-lab")
    a.add_argument("--cikti", default="gtpc_katalog.jsonl")
    a.add_argument("--sinif", action="append")
    a.add_argument("--bas", type=int, default=0)
    a.add_argument("--en-cok", type=int)
    a.add_argument("--listele", action="store_true")
    a.add_argument("--bellek", action="store_true",
                   help="her vakayı bellek şişirme kapısından geçir (sanitizer'sız derleme gerekir; bkz. lab/bellek.py)")
    a.add_argument("--bellek-tur", type=int, default=4)
    a.add_argument("--adres", nargs=4, metavar=("SGWC", "SGWU", "MME", "PGW"),
                   default=["127.0.0.3", "127.0.0.6", "127.0.0.10", "127.0.0.11"],
                   help="paralel koşumlar için farklı 127.0.0.x adresleri")
    o = a.parse_args()
    v = katalog(o.sinif)
    if o.listele:
        from collections import Counter
        print(len(v), Counter(x["sinif"] for x in v))
        return
    sgwc, sgwu, mme, pgw = o.adres
    if o.adres[2:] != ["127.0.0.10", "127.0.0.11"]:
        for x in v:
            x["secenek"] = dict(x["secenek"], parametre=dict({"mme_ip": mme, "pgw_ip": pgw},
                                                             **(x["secenek"].get("parametre") or {})))
    lab = GtpcLab(o.sgwc, o.sgwu, os.path.abspath(o.dizin), sgwc=sgwc, sgwu=sgwu, mme=mme, pgw=pgw)
    if o.bellek:
        print(bellek_calistir(lab, v[o.bas:], o.cikti, o.en_cok, o.bas, o.bellek_tur))
        return
    print(calistir(lab, v[o.bas:], o.cikti, o.en_cok, o.bas))


if __name__ == "__main__":
    main()
