#!/usr/bin/env python3
"""Kapsam kıyası: aynı (kapsam ölçümlü) UPF'te farklı desen kollarının hangi kod bölgelerine ulaştığını ölçer.
Her kol durumlu_tarama ile ayrı koşulur; ham profiller birleştirilir; llvm-cov bölgeleri (işlev, bölge sırası) düzeyinde
"çalıştı" kümeleri çıkarılır. Çıktı: kol başına kapsanan bölge, kola ÖZGÜ bölgeler (diğer kolların hiçbirinin ulaşmadığı) ve
özgü bölgelerin işlev listesi. Kâhin değil, keşif ölçüsü: "ajan kataloğun ulaşmadığı koda ulaşıyor mu?"

Kullanım: python3 kapsam_kiyas.py --upf <insa_kapsam/.../open5gs-upfd> --kaynak <kaynak> --cikti /tmp/kk \
            --kol katalog=tum --kol ajan1=/tmp/ajan_desen/HEAD.json --kol ajan2=/tmp/ajan_desen/HEAD_t2.json
"""
import argparse
import json
import os
import subprocess
import sys

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, KOK)
from fivegent.lab import kapsam     # noqa: E402

HEDEF = ("lib/pfcp", "src/upf", "lib/ipfw")


def bolgeler(ikili, profdata, kaynak):
    e = kapsam.disa_aktar(ikili, profdata)
    out = set()
    for fn in e["functions"]:
        rel = kapsam._goreli(fn["filenames"][0], kaynak)
        if not kapsam._secili(rel, HEDEF):
            continue
        ad = fn["name"].split(":")[-1]
        for i, r in enumerate(fn["regions"]):
            if r[5] == 0 and r[7] == 0 and r[4] > 0:
                out.add((rel, ad, i))
    return out


def kos(upf, kaynak, ad, kol, cikti, n):
    cal = os.path.join(cikti, ad)
    kd = os.path.join(cal, "prof")
    os.makedirs(kd, exist_ok=True)
    arg = [sys.executable, os.path.join(KOK, "fivegent", "lab", "durumlu_tarama.py"), "--ikili", upf, "--calisma", cal,
           "--adres", "127.0.%d.7" % n, "--cp-adres", "127.0.%d.8" % n, "--metrik", str(32000 + n), "--tun", "ogsk%d" % n,
           "--zaman", "1000000000", "--desen", "--kaynak", kaynak, "--yanit-zaman", "0.5", "--kapsam-dizini", kd]
    arg += ["--desen-siniflar", "tum"] if kol == "tum" else ["--desen-siniflar", "yok", "--desen-ek", kol]
    with open(os.path.join(cal, "tarama.log"), "w") as g:
        subprocess.run(arg, stdout=g, stderr=subprocess.STDOUT, cwd=KOK)
    pd, _ = kapsam.birlestir(kd, os.path.join(cal, "birlesik.profdata"))
    return pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upf", required=True); ap.add_argument("--kaynak", required=True); ap.add_argument("--cikti", required=True)
    ap.add_argument("--kol", action="append", required=True, help="ad=tum (katalog) ya da ad=<desen json>")
    a = ap.parse_args()
    kume = {}
    for i, k in enumerate(a.kol):
        ad, kol = k.split("=", 1)
        pd = kos(a.upf, a.kaynak, ad, kol, a.cikti, 160 + i)
        kume[ad] = bolgeler(a.upf, pd, a.kaynak) if pd else set()
        print(ad, "kapsanan bölge:", len(kume[ad]), flush=True)
    tum = set().union(*kume.values())
    sonuc = {"toplam_birlesik": len(tum), "kollar": {}}
    for ad, s in kume.items():
        diger = set().union(*[v for k, v in kume.items() if k != ad]) if len(kume) > 1 else set()
        ozgu = s - diger
        islev = {}
        for rel, fn, _ in ozgu:
            islev["%s:%s" % (rel, fn)] = islev.get("%s:%s" % (rel, fn), 0) + 1
        sonuc["kollar"][ad] = {"kapsanan": len(s), "ozgu": len(ozgu),
                               "ozgu_islevler": sorted(islev.items(), key=lambda x: -x[1])[:25]}
    json.dump(sonuc, open(os.path.join(a.cikti, "kapsam_kiyas.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(sonuc, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
