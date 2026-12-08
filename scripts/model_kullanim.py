#!/usr/bin/env python3
"""Model kullanım özeti: denetim kaydından (fivegent/guvenlik/model_uc.py) model ve bileşen başına çağrı, token ve kredi.

Kullanım: python3 scripts/model_kullanim.py [KAYIT.jsonl] [--markdown]
Kayıt yolu verilmezse FIVEGENT_DENETIM_KAYDI ya da ~/.fivegent/model-denetim.jsonl okunur.
"""

import json
import os
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def kredi(x):
    try:
        return Decimal(str(x)) if x is not None else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


def ozetle(satirlar):
    modeller = defaultdict(lambda: {"cagri": 0, "basarili": 0, "girdi": 0, "cikti": 0, "dusunme": 0, "kredi": Decimal(0)})
    kaynaklar = defaultdict(lambda: {"cagri": 0, "kredi": Decimal(0)})
    kalan, ilk, son = None, None, None
    for s in satirlar:
        m = modeller[s.get("model") or "?"]
        m["cagri"] += 1
        m["basarili"] += s.get("sonuc") == "tamam"
        m["girdi"] += s.get("girdi_token") or 0
        m["cikti"] += s.get("cikti_token") or 0
        m["dusunme"] += s.get("dusunme_token") or 0
        m["kredi"] += kredi(s.get("kredi_harcanan"))
        k = kaynaklar[s.get("kaynak") or "?"]
        k["cagri"] += 1
        k["kredi"] += kredi(s.get("kredi_harcanan"))
        if s.get("kredi_kalan") is not None:
            kalan = s["kredi_kalan"]
        ilk = ilk or s.get("zaman")
        son = s.get("zaman") or son
    return modeller, kaynaklar, kalan, ilk, son


def yaz(modeller, kaynaklar, kalan, ilk, son):
    print("Dönem: %s → %s" % (ilk, son))
    print("\n| Model | Çağrı (başarılı) | Girdi token | Çıktı token | Düşünme token | Harcanan kredi (CR) |")
    print("|---|---|---|---|---|---|")
    for ad, m in sorted(modeller.items()):
        print("| %s | %d (%d) | %d | %d | %d | %s |" % (ad, m["cagri"], m["basarili"], m["girdi"], m["cikti"], m["dusunme"], m["kredi"]))
    print("\n| Bileşen | Çağrı | Harcanan kredi (CR) |")
    print("|---|---|---|")
    for ad, k in sorted(kaynaklar.items()):
        print("| %s | %d | %s |" % (ad, k["cagri"], k["kredi"]))
    print("\nSon görülen kalan kredi: %s CR" % (kalan if kalan is not None else "bilinmiyor"))


def main():
    arg = [a for a in sys.argv[1:] if not a.startswith("--")]
    yol = arg[0] if arg else (os.environ.get("FIVEGENT_DENETIM_KAYDI") or os.path.expanduser("~/.fivegent/model-denetim.jsonl"))
    if not os.path.exists(yol):
        print("kayıt yok: %s" % yol)
        return 1
    satirlar = [json.loads(s) for s in open(yol, encoding="utf-8") if s.strip()]
    yaz(*ozetle(satirlar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
