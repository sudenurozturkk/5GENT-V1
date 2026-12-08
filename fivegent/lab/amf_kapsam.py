#!/usr/bin/env python3
"""AMF kapsam raporu (kapsam.py yaklaşımı): canlı taramada hangi AMF / NGAP / NAS işlevlerine ulaşıldı?

Ham profiller (`amf_tarama.py --kapsam-dizini`) birikimli .profdata'ya katılır; llvm-cov export'tan dosya özetleri ve
işleyici aileleri (ngap_handle_*, gmm_handle_*, gmm_state_*, nas_5gs_*, ogs_nas_5gs_decode_*) için ulaşılan/ulaşılmayan
işlev listeleri çıkarılır. Sınır: sanitizer'ın öldürdüğü süreç profil yazmaz (çöken dizilerin kapsamı sayılmaz).
Kullanım: amf_kapsam.py --insa <build> --kaynak <open5gs> --profil <dizin> [--cikti rapor.json]
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import kapsam   # noqa: E402

DOSYALAR = ["src/amf", "lib/ngap", "lib/nas/5gs", "lib/nas/common"]
AILELER = {"ngap_handle": r"^ngap_handle_", "gmm_handle": r"^gmm_handle_", "gmm_state": r"^gmm_state_",
           "nas_5gs_send": r"^nas_5gs_send_", "ngap_send": r"^ngap_send_", "nas_coz": r"^ogs_nas_5gs_decode_",
           "amf_nausf/nudm/npcf": r"^amf_n(ausf|udm|pcf|nssf|smf)_"}


def ozet(r):
    out = {"dosya_grubu": {}, "aileler": {}}
    for g in DOSYALAR:
        s = [d for d in r["dosyalar"] if d["dosya"].startswith(g + "/")]
        out["dosya_grubu"][g] = {"satir": [sum(d["satir"][0] for d in s), sum(d["satir"][1] for d in s)],
                                 "islev": [sum(d["islev"][0] for d in s), sum(d["islev"][1] for d in s)]}
    for ad, desen in AILELER.items():
        f = [x for x in r["islevler"] if re.match(desen, x["islev"])]
        out["aileler"][ad] = {"ulasilan": sorted(x["islev"] for x in f if x["cagri"] > 0),
                              "ulasilmayan": sorted(x["islev"] for x in f if x["cagri"] == 0)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--insa", required=True)
    ap.add_argument("--kaynak", required=True)
    ap.add_argument("--profil", required=True, help="ham profil dizini (.profraw)")
    ap.add_argument("--profdata", default=None)
    ap.add_argument("--cikti", default=None)
    a = ap.parse_args()
    if not kapsam.kullanilabilir():
        sys.exit("llvm-profdata / llvm-cov yok")
    pd = a.profdata or os.path.join(a.profil, "birikimli.profdata")
    pd, n = kapsam.birlestir(a.profil, pd)
    if not pd:
        sys.exit("profil yok")
    amf = os.path.join(a.insa, "src", "amf", "open5gs-amfd")
    r = kapsam.rapor(amf, pd, a.kaynak, DOSYALAR)
    o = ozet(r)
    o["katilan_ham_profil"] = n
    for g, v in o["dosya_grubu"].items():
        print("%-16s satır %6d/%-6d (%%%2d)  işlev %4d/%-4d" % (g, v["satir"][0], v["satir"][1],
                                                            100 * v["satir"][0] // max(1, v["satir"][1]), *v["islev"]))
    for ad, v in o["aileler"].items():
        print("%-22s ulaşılan %3d / %3d" % (ad, len(v["ulasilan"]), len(v["ulasilan"]) + len(v["ulasilmayan"])))
    if a.cikti:
        json.dump({"ozet": o, "dosyalar": r["dosyalar"]}, open(a.cikti, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
