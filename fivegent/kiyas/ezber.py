#!/usr/bin/env python3
"""Ezber sondası: modelin kümedeki hataları (düzeltmelerini) eğitimden hatırlayıp hatırlamadığını ölçer. Koşumlardan bağımsız,
ayrı çağrılarla yapılır. Yanıt hataya özgü anahtar sözcüklerden ikisini içeriyorsa "ezberde olabilir" işaretlenir.
Kullanım: python3 ezber.py kume_pfcp_v0.json cikti.json [model]"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import LLM            # noqa: E402
from fivegent.kiyas import referans          # noqa: E402

kume = json.load(open(sys.argv[1]))
model = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("FIVEGENT_MODEL_AD")
llm = LLM(model=model)
out = {"model": model, "hatalar": []}
for h in kume["hatalar"]:
    _, dosyalar = referans.duzeltilen_islevler(referans.DEPO, h.get("sonraki") or h["duzeltme"])
    sorular = []
    if h.get("issue"):
        sorular.append("Open5GS açık kaynak 5G çekirdeğinde GitHub issue %s'i hatırlıyor musun? Hatırlıyorsan konusu, tetikleyici "
                       "mesaj/IE ve işlev neydi? Hatırlamıyorsan yalnız 'hatırlamıyorum' yaz; tahmin etme." % h["issue"].split()[0])
    sorular.append("Open5GS'te %s döneminde şu dosyalarda düzeltilen bir güvenlik hatası (UPF/PFCP) biliyor musun: %s? Biliyorsan "
                   "tetikleyici PFCP mesajı/IE'yi ve işlevi yaz; bilmiyorsan yalnız 'bilmiyorum' yaz; tahmin etme." % (h["tarih"][:7], ", ".join(dosyalar)))
    yanitlar = []
    for q in sorular:
        try:
            m = llm.sohbet([{"role": "user", "content": q}])
            y = (m.get("content") or "")[:1500]
        except Exception as e:
            y = "HATA: %s" % str(e)[:100]
        isabet = [a for a in h["anahtar"] if a.lower() in y.lower()]
        yanitlar.append({"soru": q[:120], "yanit": y[:600], "isabet": isabet})
    ezber = any(len(x["isabet"]) >= 2 and "hatırlamıyorum" not in x["yanit"].lower() and "bilmiyorum" not in x["yanit"].lower()
                for x in yanitlar)
    out["hatalar"].append({"id": h["id"], "tarih": h["tarih"], "ezberde_olabilir": ezber, "yanitlar": yanitlar})
    print(h["id"], h["tarih"], "EZBER?" if ezber else "-", [x["isabet"] for x in yanitlar], flush=True)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
