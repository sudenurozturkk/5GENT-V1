#!/usr/bin/env python3
"""Öğrenilmiş durum × desen kataloğu (CoreCrisis ayrımı): katalog yalnız düz yaşam döngüsünün ilk mesajlarına değil, öğrenilen
Mealy modelinin HER durumuna (o duruma götüren en kısa erişim kelimesinden sonra) uygulanır.

Girdi: öğrenme koşumunun ozet.json'u (durum erişim kelimeleri) + hedef kaynak ağacı (katalog o sürümün IE ağacından).
Her deneme: erişim kelimesi + [katalog mutasyonlu tek adım]. Çökmeler süreç geçmişiyle kaydedilir; sonra kucult.py ile
küçültülür ve kapılardan / farklılık ölçütünden geçirilir. Bu betik yalnız aday üretir.

Kullanım: python3 durum_desen.py --ozet /tmp/ogrenme/head/ozet.json --kaynak <kaynak> --ikili <upfd> --cikti /tmp/ogrenme/head_dd
"""
import argparse
import collections
import json
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import desenler                   # noqa: E402
from fivegent.ogrenme.pfcp_sul import PfcpSUL       # noqa: E402

HARF = {"assoc_setup": "ASSOC", "sess_est": "EST", "sess_mod": "MOD"}
YOK_SAY = ("cp_seid", "ue_ip")      # eşleyici yönetir


def katalog_adimlari(kaynak):
    """Katalog dizilerini (harf, ozel) çiftlerine indirger. Yalnız TEK değiştirilmiş adımı olanlar alınır."""
    out = []
    for sinif, ad, dizi in desenler.katalog(kaynak, desenler.SINIFLAR_TUM):
        degisen = []
        for i, a in enumerate(dizi):
            p = {k: v for k, v in (a.get("parametre") or {}).items() if k not in YOK_SAY}
            if a.get("sablon") == "gtpu":
                degisen.append(("GPDU", {"gtpu": a.get("parametre") or {"tur": "gpdu"}}))
            elif a.get("mutasyon") or (a.get("sablon") == "sess_est" and any(desenler.TEMEL.get(k) != v for k, v in p.items())):
                if a.get("sablon") in HARF:
                    degisen.append((HARF[a["sablon"]], {"mut": a.get("mutasyon") or [], "param": p}))
        if len(degisen) == 1:
            h, oz = degisen[0]
            if h == "EST":
                oz["param"] = dict(desenler.TEMEL, **oz.get("param", {}))
            out.append((sinif, ad, h, oz))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ozet", required=True); ap.add_argument("--kaynak", required=True); ap.add_argument("--ikili", required=True)
    ap.add_argument("--cikti", required=True); ap.add_argument("--en-cok", type=int, default=0)
    ap.add_argument("--adres", default="127.0.243.7"); ap.add_argument("--cp-on", default="127.243")
    ap.add_argument("--metrik", type=int, default=39243); ap.add_argument("--tun", default="ogsk243")
    ap.add_argument("--maskele", type=int, default=1, help="1 = mutasyonsuz hâli zaten çöken (durum, harf) hücrelerini atla")
    a = ap.parse_args()
    os.makedirs(a.cikti, exist_ok=True)
    oz = json.load(open(a.ozet))
    erisim = {d: tuple(w) for d, w in oz["erisim"].items()}
    # çökme yutucu durumu (erişimi COKME üreten) dışarıda: erişim kelimesi temiz bir duruma götürmeli
    katalog = katalog_adimlari(a.kaynak)
    sul = PfcpSUL(a.ikili, os.path.join(a.cikti, "nf"), adres=a.adres, cp_on=a.cp_on, metrik=a.metrik, tun=a.tun, yeniden_baslat_her=10)
    sonuc, sayac, t = [], collections.Counter(), time.time()
    maskeli = []
    try:
        for d, w in sorted(erisim.items(), key=lambda x: len(x[1])):
            on = sul.query(w) if w else []
            if "COKME" in on:
                continue
            # Maskeleme: bu durumda katalog şablonunun mutasyonsuz hâli zaten çöküyorsa (ör. P02'nin yarım GTP-U düğümü),
            # o harfin tüm mutasyonları aynı çökmeyi yeniden üretir; denemeler boşa gider. (29 Kasım, P17 sürümü: 4120
            # denemenin 989'u bu yüzden aynı imzaydı.) Harf başına bir sonda; çöken harfler bu durumda atlanır.
            atla = set()
            if a.maskele:
                for h in sorted({x[2] for x in katalog}):
                    sul.ozel = {"i": len(w), "param": dict(desenler.TEMEL) if h == "EST" else {}, "mut": []}
                    o = sul.query(w + (h,))
                    sul.ozel = None
                    sayac["sonda"] += 1
                    if "COKME" in o:
                        atla.add(h)
                        maskeli.append({"durum": d, "erisim": list(w), "harf": h,
                                        "konum": str(sul.cokmeler[-1][1].get("kaynak_konum"))})
                # Tek bir sonda bile çöktüyse durumun TAMAMI atlanır: 29 Kasım ikinci P17 koşumunda s3/s5/s7'de ASSOC ve GPDU
                # sondaları çöktü, EST sondası geçti; ama EST mutasyonlarının ~190'ı yine aynı P02 imzasıyla çöktü (zamana bağlı
                # yarım GTP-U düğümü). Harf düzeyi maskeleme yetmiyor.
                if atla:
                    atla = {x[2] for x in katalog}
            for sinif, ad, h, ozel in katalog:
                if a.en_cok and sayac["deneme"] >= a.en_cok:
                    break
                if h in atla:
                    sayac["maskeli"] += 1
                    continue
                sul.ozel = dict(ozel, i=len(w))
                o = sul.query(w + (h,))
                sul.ozel = None
                sayac["deneme"] += 1
                if o[-1] == "COKME" or "COKME" in o:
                    k, s, g = sul.cokmeler[-1]
                    sonuc.append({"durum": d, "erisim": list(w), "harf": h, "sinif": sinif, "desen": ad, "ozel": ozel,
                                  "siniflandirma": s, "surec_gecmisi": g})
                    sayac["cokme"] += 1
    finally:
        sul.kapat()
    tekil = collections.OrderedDict()
    for r in sonuc:
        tekil.setdefault(str(r["siniflandirma"].get("kaynak_konum")), []).append(r)
    ozet = {"ikili": a.ikili, "durum": len(erisim), "katalog_adimi": len(katalog), "deneme": sayac["deneme"],
            "cokme": sayac["cokme"], "sonda": sayac["sonda"], "maskeli_atlanan": sayac["maskeli"], "maskeli_hucre": maskeli,
            "sure_sn": round(time.time() - t),
            "imzalar": [{"konum": k, "sayi": len(v), "hata_sinifi": v[0]["siniflandirma"].get("hata_sinifi"),
                         "ornek": {x: v[0][x] for x in ("durum", "erisim", "harf", "sinif", "desen")}} for k, v in tekil.items()]}
    json.dump({"ozet": ozet, "cokmeler": sonuc}, open(os.path.join(a.cikti, "durum_desen.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
