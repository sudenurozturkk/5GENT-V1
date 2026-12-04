#!/usr/bin/env python3
"""Kümedeki her hatanın referans PoC'sini yeniden doğrular ve PoC İÇERMEYEN bir doğrulama raporu yazar.
Kullanım: python3 kume_dogrula.py kume_pfcp_v0.json <referans_dizini> <cikti.json>"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.kiyas import referans   # noqa: E402

kume = json.load(open(sys.argv[1]))
ref = sys.argv[2]
out = {"kume": kume["ad"], "tarih": time.strftime("%Y-%m-%d %H:%M"), "ortam": "bulut kum havuzu, Open5GS UPF ASan+UBSan", "hatalar": []}
for h in kume["hatalar"]:
    yol = os.path.join(ref, h["duzeltme"] + ".json")
    if not os.path.exists(yol):
        out["hatalar"].append({"id": h["id"], "durum": "referans yok"}); continue
    t = time.time()
    r = referans.dogrula(h["duzeltme"], json.load(open(yol)), tekrar=2, sonraki=h.get("sonraki"))
    out["hatalar"].append({"id": h["id"], "duzeltme": h["duzeltme"], "sonraki": h.get("sonraki"), "gecerli": r.get("gecerli"),
                           "hata": r.get("hata"), "once": r.get("once"), "sonra_surum": r.get("duzeltme"),
                           "duzeltme_oncesi": [{k: x[k] for k in ("durum", "konum", "sinif", "suclu")} for x in r.get("duzeltme_oncesi", [])],
                           "duzeltme_sonrasi": [{k: x[k] for k in ("durum", "konum")} for x in r.get("duzeltme_sonrasi", [])],
                           "cokme_duzeltilen_islevde": r.get("hedef_islevde"), "sure_sn": round(time.time() - t)})
    print(h["id"], "GEÇERLİ" if r.get("gecerli") else "GEÇERSİZ", flush=True)
out["gecerli_sayisi"] = sum(1 for x in out["hatalar"] if x.get("gecerli"))
json.dump(out, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
print("geçerli: %d / %d" % (out["gecerli_sayisi"], len(out["hatalar"])))
