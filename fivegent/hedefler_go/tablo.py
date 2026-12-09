#!/usr/bin/env python3
"""olcum.py sonuçlarından paket × kol ölçüm tablosu (Markdown).

Sütunlar: yürütme, deyim kapsamı, benzersiz panik imzası, doğrulanmış bulgu, yanlış alarm.
  * doğrulanmış bulgu: --dogrulanan JSON'undaki imzalar (kapılardan geçmiş: K1 2/2, K2 hedefte, Y1) ile kesişim;
  * yanlış alarm: girdisi olmayan çökme (ör. kapanışta zaman aşımı) ya da suçlu çerçevesi harness/süzgeç dosyası olan imza.

Kullanım: python3 fivegent/hedefler_go/tablo.py --dogrulanan d.json DIZIN [DIZIN...]
"""
import argparse
import json
import os


def satir(s, dogrulanan):
    imzalar = s.get("benzersiz_imza", [])
    cokmeler = [c for f in s.get("fuzzlar", []) for c in f.get("cokmeler", [])]
    # girdisiz çökme yalnız imzası başka yoldan doğrulanmadıysa yanlış alarmdır (ör. tohum oynatmasında yakalanan gerçek panik değil)
    yanlis = {c.get("imza") or "?" for c in cokmeler
              if c.get("girdi_hex") is None and c.get("durum") != "hata" and (c.get("imza") or "?") not in dogrulanan}
    yanlis |= {i for i in imzalar if "zz_" in i or i == "?"}
    gercek = [i for i in imzalar if i not in yanlis]
    dogru = [i for i in gercek if i in dogrulanan]
    k = s.get("kapsam") or {}
    return {"hedef": s["hedef"], "kol": s["kol"], "exec": s.get("exec", 0),
            "kapsam": "%.2f%% (%s/%s)" % (k["yuzde"], k["ortulen"], k["deyim"]) if "yuzde" in k else "—",
            "panik": len(gercek), "dogrulanan": len(dogru), "yanlis": len(yanlis), "sure": s.get("sure")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dogrulanan", default=None)
    p.add_argument("dizinler", nargs="+")
    a = p.parse_args()
    dogrulanan = set(json.load(open(a.dogrulanan))) if a.dogrulanan else set()
    print("| Paket | Kol | Süre (sn) | Yürütme | Deyim kapsamı | Benzersiz panik | Doğrulanmış bulgu | Yanlış alarm |")
    print("|---|---|---|---|---|---|---|---|")
    for d in a.dizinler:
        y = os.path.join(d, "sonuc.json")
        if not os.path.exists(y):
            continue
        r = satir(json.load(open(y)), dogrulanan)
        print("| %(hedef)s | %(kol)s | %(sure)s | %(exec)s | %(kapsam)s | %(panik)d | %(dogrulanan)d | %(yanlis)d |" % r)


if __name__ == "__main__":
    main()
