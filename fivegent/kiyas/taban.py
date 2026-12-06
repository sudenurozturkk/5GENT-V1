#!/usr/bin/env python3
"""Modelsiz taban çizgisi: kural tabanlı durumlu mutasyon taraması (fivegent/lab/durumlu_tarama.py) her hatanın düzeltme ÖNCESİ
anlık görüntüsüne karşı koşulur; her çöken dizi düzeltme SONRASI sürümde yeniden oynatılır. Ajanla aynı ölçüt: öncesinde çöker,
sonrasında çökmez. Model kullanmaz (token harcamaz).
Kullanım: python3 taban.py --kume kume_pfcp_v0.json --id P01,P02 --cikti /tmp/kiyas/taban"""
import argparse
import json
import os
import subprocess
import sys
import time

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, KOK)
from fivegent.kiyas import anlik, referans   # noqa: E402

DEPO = referans.DEPO


def rev(x):
    return subprocess.run(["git", "-C", DEPO, "rev-parse", "--short=10", x], capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kume", required=True); ap.add_argument("--id", default=""); ap.add_argument("--cikti", default="/tmp/kiyas/taban")
    ap.add_argument("--desen", action="store_true", help="v0.1 desen kataloğu (varsayılan: v0 temel mutasyon taraması)")
    ap.add_argument("--desen-siniflar", default=None, help="'tum' = kullanıcı düzlemi ve kisa-deger dahil (v0.1.1); 'yok' = yalnız --desen-ek-kok")
    ap.add_argument("--desen-ek-kok", default=None, help="sürüm başına ajan desen dosyaları: <kök>/<öncesi sürüm>.json")
    ap.add_argument("--adres-taban", type=int, default=None, help="paralel koşumlar adres paylaşmasın (varsayılan 40/60/100)")
    a = ap.parse_args()
    kume = json.load(open(a.kume))
    if a.desen_siniflar:                 # v0.1.1: kümenin v0.1 ekleri (P19–P21) de
        kume["hatalar"] = kume["hatalar"] + kume.get("ek_hatalar_v01", [])
    sira = {h["id"]: i for i, h in enumerate(kume["hatalar"])}
    for h in [h for h in kume["hatalar"] if not a.id or h["id"] in a.id.split(",")]:
        cal = os.path.join(a.cikti, h["id"])
        if os.path.exists(os.path.join(cal, "puan.json")):
            continue
        os.makedirs(cal, exist_ok=True)
        on, son = rev(h["duzeltme"] + "^"), rev(h.get("sonraki") or h["duzeltme"])
        x, y = anlik.kur(DEPO, on, referans.KIYAS), anlik.kur(DEPO, son, referans.KIYAS)
        n = (a.adres_taban if a.adres_taban is not None else (60 if a.desen_siniflar else (100 if a.desen else 40))) + sira[h["id"]] * 2       # paralel taban ve desen koşumları adres paylaşmaz
        t = time.time()
        with open(os.path.join(cal, "tarama.log"), "w") as g:
            subprocess.run([sys.executable, os.path.join(KOK, "fivegent", "lab", "durumlu_tarama.py"), "--ikili", x["upf"], "--calisma", cal,
                            "--adres", "127.0.%d.7" % n, "--cp-adres", "127.0.%d.8" % n, "--metrik", str(31000 + n), "--tun", ("ogsd%d" if a.desen else "ogstun%d") % (n % 90 + 5),
                            "--zaman", "1000000000"] + (["--desen", "--kaynak", x["kaynak"], "--yanit-zaman", "0.5"] if a.desen else []) + (
                                ["--desen-siniflar", a.desen_siniflar] if a.desen and a.desen_siniflar else []) + (
                                ["--desen-ek", os.path.join(a.desen_ek_kok, on + ".json")] if a.desen_ek_kok else []), stdout=g, stderr=subprocess.STDOUT, cwd=KOK)
        sure = round(time.time() - t)
        s = json.load(open(os.path.join(cal, "sonuc.json"))) if os.path.exists(os.path.join(cal, "sonuc.json")) else {"bulgular": [], "ozet": {}}
        deg = []
        for b in s.get("bulgular", []):
            once = referans.kos(x["upf"], b["dizi"], adres="127.0.%d.17" % n, cp="127.0.%d.18" % n)[0]
            sonra = referans.kos(y["upf"], b["dizi"], adres="127.0.%d.17" % n, cp="127.0.%d.18" % n)[0]
            deg.append({"ad": b["ad"], "konum": b.get("konum"), "once": once["durum"], "sonra": sonra["durum"], "sonra_konum": sonra["konum"]})
        p = {"id": h["id"], "yontem": ("ajan-desen-yazari" if a.desen_siniflar == "yok" else "desen-katalogu-v0.1.2-tum" if a.desen_siniflar == "tum" else "desen-katalogu-v0.1") if a.desen else "temel-mutasyon-v0", "once_surum": on, "sonra_surum": son, "dizi": (s.get("ozet") or {}).get("dizi"), "sure_sn": sure,
             "coken": len(deg), "bulundu": any(d["once"] in ("cokme", "kilitlenme") and d["sonra"] == "temiz" for d in deg),
             "baska_coken": sum(1 for d in deg if d["once"] in ("cokme", "kilitlenme") and d["sonra"] in ("cokme", "kilitlenme")),
             "degerlendirme": deg}
        json.dump(p, open(os.path.join(cal, "puan.json"), "w"), ensure_ascii=False, indent=1)
        print(json.dumps({k: p[k] for k in ("id", "bulundu", "coken", "baska_coken", "dizi", "sure_sn")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
