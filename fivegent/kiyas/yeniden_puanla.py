#!/usr/bin/env python3
"""Kıyas sonuçlarını YENİDEN PUANLAR: kayıttaki her çöken dizi düzeltme öncesi ve sonrası anlık görüntüde, tek işçide ve tekil
tun adıyla yeniden oynatılır.

Neden (28 Kasım 2026): `referans.kos` tüm yeniden oynatmalarda aynı tun adını (ogstun97) kullanıyordu. Paralel işçilerin
oynatmaları çakışınca ikinci UPF "Device or resource busy" ile BAŞLATILAMIYORDU. Ölçüt "öncesinde çöker, sonrasında temiz"
olduğundan bu yalnız YANLIŞ NEGATİF üretebilir; yine de etkilenen sonuçlar düzeltilmiş kodla yeniden puanlanır. İlk puanlama
`ilk_puanlama` alanında saklanır.

Kullanım: python3 yeniden_puanla.py /tmp/kiyas/taban [/tmp/kiyas/desen ...] [--yalniz-etkilenen]
"""
import glob
import json
import os
import sys

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, KOK)
from fivegent.kiyas import anlik, referans   # noqa: E402

# Süreç başına adres: 29 Kasım'da iki yeniden puanlama aynı adresi kullanınca bir yeniden oynatma diğer sürecin UPF'ine
# gitti ve hibrit P08'de yanlış "sonrası temiz" (yanlış pozitif) üretti.
_o = 200 + os.getpid() % 50
ADRES, CP = "127.0.%d.17" % _o, "127.0.%d.18" % _o


def teyit(pj, tekrar=2):
    """Bulundu sayılan her dizinin düzeltme SONRASI temizliğini 'tekrar' kez daha doğrular; herhangi biri çökerse o dizi
    bulundu sayılmaz. Sonuç puan.json'a 'teyit' alanı olarak yazılır."""
    p = json.load(open(pj))
    cal = os.path.dirname(pj)
    b = anlik.kur(referans.DEPO, p["sonra_surum"], referans.KIYAS)
    a = anlik.kur(referans.DEPO, p["once_surum"], referans.KIYAS)
    diz = {k: d for k, d, _, _ in diziler(cal)}
    sonuc = []
    for d in p.get("degerlendirme", []):
        if not (d.get("once") in ("cokme", "kilitlenme") and d.get("sonra") == "temiz"):
            continue
        k = d.get("anahtar") or d.get("dizi_id") or d.get("ad")
        if k not in diz:
            continue
        s = [x["durum"] for x in referans.kos(b["upf"], diz[k], adres=ADRES, cp=CP, tekrar=tekrar)]
        o = [x["durum"] for x in referans.kos(a["upf"], diz[k], adres=ADRES, cp=CP, tekrar=1)]
        tamam = all(x == "temiz" for x in s) and o[0] in ("cokme", "kilitlenme")
        d["teyit"] = {"sonra": s, "once": o, "gecti": tamam}
        sonuc.append(tamam)
    if sonuc:
        p["teyit_edildi"] = any(sonuc)
        if not any(sonuc):
            p["bulundu"] = False
            p["teyit_notu"] = "farklılık teyitte tutmadı (düzeltme sonrası tekrarda çöktü ya da öncesinde çökmedi)"
            if "ajan_buldu" in p:
                p["ajan_buldu"] = p["desen_buldu"] = False
        else:
            ok = [d for d in p["degerlendirme"] if (d.get("teyit") or {}).get("gecti")]
            if "ajan_buldu" in p:
                p["ajan_buldu"] = any(d.get("kaynak") == "ajan" for d in ok)
                p["desen_buldu"] = any(d.get("kaynak") == "desen" for d in ok)
        json.dump(p, open(pj, "w"), ensure_ascii=False, indent=1)
    return p, sonuc


def diziler(cal):
    """(anahtar, dizi, kaynak) listesi: taban/desen (sonuc.json) ya da ajan koşusu (cokme_dizileri.json + hibrit ön tarama)."""
    out = []
    c = os.path.join(cal, "cokme_dizileri.json")
    if os.path.exists(c):
        for k, v in json.load(open(c)).items():
            out.append((k, v["dizi"], "ajan", v.get("konum")))
    s = os.path.join(cal, "desen", "sonuc.json") if os.path.exists(c) else os.path.join(cal, "sonuc.json")
    if os.path.exists(s):
        for i, b in enumerate(json.load(open(s)).get("bulgular", [])):
            out.append(("desen%d" % (i + 1) if os.path.exists(c) else b["ad"], b["dizi"], "desen" if os.path.exists(c) else "tarama",
                        b.get("konum")))
    return out


def puanla(pj):
    p = json.load(open(pj))
    cal = os.path.dirname(pj)
    a = anlik.kur(referans.DEPO, p["once_surum"], referans.KIYAS)
    b = anlik.kur(referans.DEPO, p["sonra_surum"], referans.KIYAS)
    deg = []
    for k, dizi, kaynak, konum in diziler(cal):
        once = referans.kos(a["upf"], dizi, adres=ADRES, cp=CP)[0]
        sonra = referans.kos(b["upf"], dizi, adres=ADRES, cp=CP)[0]
        deg.append({"anahtar": k, "kaynak": kaynak, "konum": konum, "once": once["durum"], "once_konum": once["konum"],
                    "sonra": sonra["durum"], "sonra_konum": sonra["konum"]})
    bul = [d for d in deg if d["once"] in ("cokme", "kilitlenme") and d["sonra"] == "temiz"]
    if "ilk_puanlama" not in p:
        p["ilk_puanlama"] = {k: p.get(k) for k in ("bulundu", "degerlendirme", "baska_coken", "coken", "ajan_buldu", "desen_buldu")}
    p.update({"puanlama_surumu": 2, "degerlendirme": deg, "bulundu": bool(bul), "coken": len(deg),
              "baska_coken": sum(1 for d in deg if d["once"] in ("cokme", "kilitlenme") and d["sonra"] in ("cokme", "kilitlenme")),
              "baslatilamadi": sum(1 for d in deg if "baslatilamadi" in (d["once"], d["sonra"]))})
    if any(d["kaynak"] == "ajan" for d in deg) or "ajan_buldu" in p:
        p["ajan_buldu"] = any(d["kaynak"] == "ajan" for d in bul)
        p["desen_buldu"] = any(d["kaynak"] == "desen" for d in bul)
    json.dump(p, open(pj, "w"), ensure_ascii=False, indent=1)
    return p


def main():
    if "--teyit" in sys.argv:
        for kok in [x for x in sys.argv[1:] if not x.startswith("--")]:
            for pj in sorted(glob.glob(os.path.join(kok, "*", "puan.json"))):
                if not json.load(open(pj)).get("bulundu"):
                    continue
                p, s = teyit(pj)
                print(json.dumps({"kok": os.path.basename(kok), "id": p["id"], "teyit": s, "bulundu": p["bulundu"]}, ensure_ascii=False), flush=True)
        return
    yalniz = "--yalniz-etkilenen" in sys.argv
    for kok in [x for x in sys.argv[1:] if not x.startswith("--")]:
        for pj in sorted(glob.glob(os.path.join(kok, "*", "puan.json"))):
            p = json.load(open(pj))
            etk = any("baslatilamadi" in (d.get("once"), d.get("sonra")) for d in p.get("degerlendirme", []))
            if yalniz and not etk:
                continue
            ilk = p.get("bulundu")
            y = puanla(pj)
            print(json.dumps({"kok": os.path.basename(kok), "id": y["id"], "etkilenmisti": etk, "ilk_bulundu": ilk,
                              "yeni_bulundu": y["bulundu"], "coken": y["coken"], "baslatilamadi": y["baslatilamadi"]},
                             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
