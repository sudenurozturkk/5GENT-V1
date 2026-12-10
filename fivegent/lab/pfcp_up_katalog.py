"""Kontrol tarafı PFCP desen kataloğu (modelsiz): sahte SGW-U, SGW-C'ye giden PFCP yanıtlarını ve UP'den gelen Session
Report Request'i iFinder'ın hata sınıflarıyla (eksik alan, bozuk alan, geçersiz değer, geçersiz durum) bozar.

Her vaka: {"ad", "sinif", "dizi", "secenek"}; secenek GtpcLab.dizi_calistir'e geçer (up_mutasyon, up_sessiz).
Kullanım: python3 -m fivegent.lab.pfcp_up_katalog --sgwc .../open5gs-sgwcd --cikti sonuc.jsonl
"""
import argparse
import json
import os

from . import gtpc_katalog as gk
from . import pfcp
from . import pfcp_up

CSR, MBR = gk.CSR, gk.MBR
DSR = {"yon": "s11", "sablon": "delete_session_request"}
RAPOR = {"yon": "up", "rapor": True}
# hangi yanıt hangi diziyle tetiklenir
YANIT_DIZI = {"sess_est_response": [CSR], "sess_mod_response": [CSR, MBR], "sess_del_response": [CSR, MBR, DSR],
              "assoc_setup_response": [CSR]}
DEGERLER = {"cause": ["00", "40", "ff"], "f_seid": ["00", "0000000000000000000000", "01" + "00" * 8 + "7f000001",
                                                    "03" + "00" * 8 + "7f000001" + "00" * 16],
            "f_teid": ["00", "01", "0100000000", "02" + "00" * 4 + "00" * 16, "04"], "pdr_id": ["0000", "ffff", "00"],
            "node_id": ["00", "0200", "ff7f000001"], "up_function_features": ["", "ff", "ffffffffffff"],
            "recovery_time_stamp": ["00000000", "ffffffff", "00"], "report_type": ["00", "ff", "02"]}


def _ornek_ies(ad):
    ist = {"ch_pdr": [1, 2], "cp_seid": 1}
    if ad == "sess_report_request":
        return [pfcp.ie(pfcp.IE["report_type"], b"\x01"),
                pfcp.ie(pfcp.IE["downlink_data_report"], alt=[pfcp.ie(pfcp.IE["pdr_id"], b"\x00\x01")])]
    return pfcp_up.yanit_ies(ad, ist, "127.0.0.6", 1)


def _yollar(ies, onek=()):
    out = []
    for x in ies:
        y = list(onek) + [pfcp.ad_bul(x["tip"])]
        out.append((y, x))
        if x.get("alt") is not None:
            out += _yollar(x["alt"], y)
    return out


def mutasyonlar(ad):
    goruldu = set()   # aynı türden iki IE (ör. iki Created PDR) aynı yolu verir; mutasyon ilk eşleşene uygulanır
    for yol, d in _yollar(_ornek_ies(ad)):
        if tuple(yol) in goruldu:
            continue
        goruldu.add(tuple(yol))
        son = yol[-1]
        y = "/".join(yol)
        yield "eksik-alan", "sil " + y, [{"islem": "ie_sil", "yol": yol}]
        uz = len(pfcp.ie_kodla(d)) - 4
        if d.get("alt") is None:
            yield "bozuk-alan", "boş " + y, [{"islem": "ie_deger", "yol": yol, "hex": ""}]
            if uz > 1:
                yield "bozuk-alan", "1 bayt " + y, [{"islem": "ie_deger", "yol": yol, "hex": d["deger"][:1].hex()}]
        yield "bozuk-alan", "uzunluk fazla " + y, [{"islem": "uzunluk_boz", "yol": yol, "uzunluk": uz + 40}]
        for h in DEGERLER.get(son, []):
            yield "gecersiz-deger", "%s=%s" % (y, h[:16]), [{"islem": "ie_deger", "yol": yol, "hex": h}]
        if son in ("created_pdr", "downlink_data_report"):
            yield "kaynak-tuketimi", "20x " + y, [{"islem": "cogalt", "yol": yol, "tekrar": 20}]


def katalog(siniflar=None):
    vakalar = []

    def ekle(ad, sinif, dizi, **secenek):
        if not siniflar or sinif in siniflar:
            vakalar.append({"ad": ad, "sinif": sinif, "dizi": dizi, "secenek": secenek})

    for yanit, dizi in YANIT_DIZI.items():
        for sinif, et, m in mutasyonlar(yanit):
            ekle("UP %s: %s" % (yanit, et), sinif, dizi + [{"bekle": 0.5}], up_mutasyon={yanit: m})
    for sinif, et, m in mutasyonlar("sess_report_request"):
        ekle("UP sess_report_request: %s" % et, sinif, [CSR, MBR, dict(RAPOR, mutasyon=m), {"bekle": 0.5}])
    # geçersiz durum
    for yanit in ("sess_est_response", "sess_mod_response", "sess_del_response"):
        ekle("UP %s yanıtsız" % yanit, "gecersiz-durum", YANIT_DIZI[yanit] + [{"bekle": 4}], up_sessiz={yanit: True})
    ekle("UP oturum kurulmadan rapor", "gecersiz-durum", [RAPOR, {"bekle": 0.5}])
    ekle("UP silinen oturuma rapor", "gecersiz-durum", [CSR, MBR, DSR, RAPOR, {"bekle": 0.5}])
    ekle("UP kesilmiş oturumda iki rapor", "gecersiz-durum", [CSR, MBR, RAPOR, RAPOR, {"bekle": 0.5}])
    return vakalar


def main():
    from .gtpc_lab import GtpcLab
    a = argparse.ArgumentParser()
    a.add_argument("--sgwc", required=True)
    a.add_argument("--dizin", default="/tmp/pfcp-up-lab")
    a.add_argument("--cikti", default="pfcp_up_katalog.jsonl")
    a.add_argument("--sinif", action="append")
    a.add_argument("--bas", type=int, default=0)
    a.add_argument("--en-cok", type=int)
    a.add_argument("--listele", action="store_true")
    a.add_argument("--adres", nargs=4, metavar=("SGWC", "SGWU", "MME", "PGW"),
                   default=["127.0.0.3", "127.0.0.6", "127.0.0.10", "127.0.0.11"])
    o = a.parse_args()
    v = katalog(o.sinif)
    if o.listele:
        from collections import Counter
        print(len(v), Counter(x["sinif"] for x in v))
        return
    sgwc, sgwu, mme, pgw = o.adres
    for x in v:
        x["secenek"] = dict(x["secenek"], parametre={"mme_ip": mme, "pgw_ip": pgw})
    lab = GtpcLab(o.sgwc, None, os.path.abspath(o.dizin), sgwc=sgwc, sgwu=sgwu, mme=mme, pgw=pgw, sahte_sgwu=True)
    print(gk.calistir(lab, v[o.bas:], o.cikti, o.en_cok, o.bas))


if __name__ == "__main__":
    main()
