#!/usr/bin/env python3
"""Gerçek bileşen kapısı: sahte bileşenle (sahte UPF) gösterilmiş bir çökme, gerçek bileşenle de oluyor mu?

Neden: sahte UPF her PFCP isteğini kabul eder. Gerçek bir UPF bazı geçersiz istekleri reddeder (yanıtta ret nedeni
döner). Sahte bileşenin bu "her şeyi kabul et" davranışına dayanan çökme bir lab olgusudur; bulgu sayılmaz.
Kapı her diziyi iki kez koşar: sahte UPF ile ve gerçek `open5gs-upfd` ile (ağ ad alanında, ogstun kurularak). Hüküm:
  gercek        : gerçek bileşenle de aynı konumda çöktü
  lab-olgusu    : yalnız sahte bileşenle çöktü (gerçek bileşenle N/N temiz)
  uretilemedi   : sahte bileşenle de çökmedi
  farkli-konum  : gerçek bileşenle çöktü ama başka konumda (ayrıca incelenmeli)
Gerektirdiği lab: `AmfLab(..., gercek_upf=True)` desteği (yoksa açık hata verir). Yalnız 127.0.0.x ve bizim başlattığımız süreçler.
"""
import argparse
import inspect
import json
import os
import subprocess
import sys
import tempfile

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _tek_kosu(insa, mongod, dizi_yolu, gercek, calisma):
    """Bir koşu, ayrı süreçte ve (gerçek UPF için) ayrı ağ ad alanında. Dönüş: {"durum", "nf", "konum"}."""
    betik = (
        "import json,sys; sys.path.insert(0, %r)\n"
        "from fivegent.lab.amf_lab import AmfLab\n"
        "lab = AmfLab(%r, %r, %r, pdu=True, gercek_upf=%r)\n"
        "lab.altyapi_baslat()\n"
        "r = lab.dizi_calistir(json.load(open(%r)), taze=True)\n"
        "s = r.get('siniflandirma') or {}\n"
        "print('@@SONUC ' + json.dumps({'durum': r.get('durum'), 'nf': r.get('nf'), 'konum': s.get('kaynak_konum') or s.get('suclu_cerceve')}))\n"
        "lab.durdur(hepsi=True)\n" % (os.path.abspath(KOK), insa, calisma, mongod, gercek, dizi_yolu))
    komut = [sys.executable, "-c", betik]
    if gercek:      # gerçek UPF ogstun ister; yalıtılmış ağ ad alanında
        komut = ["unshare", "-n", "sh", "-c", "ip link set lo up && exec \"$@\"", "sh"] + komut
    p = subprocess.run(komut, capture_output=True, text=True, timeout=600)
    for satir in p.stdout.splitlines():
        if satir.startswith("@@SONUC "):
            return json.loads(satir[8:])
    return {"durum": "baslatilamadi", "nf": None, "konum": None, "hata": (p.stderr or p.stdout)[-400:]}


def _konum_kisa(k):
    return (k or "").split("/src/")[-1].split("/lib/")[-1].rsplit(":", 1)[0] if k else None


def kapi(insa, mongod, dizi_yolu, tekrar=2, calisma_kok=None):
    calisma_kok = calisma_kok or tempfile.mkdtemp(prefix="gercek-kapi-")
    sahte = [_tek_kosu(insa, mongod, dizi_yolu, False, os.path.join(calisma_kok, "s%d" % i)) for i in range(tekrar)]
    gercek = [_tek_kosu(insa, mongod, dizi_yolu, True, os.path.join(calisma_kok, "g%d" % i)) for i in range(tekrar)]
    sc = [k for k in sahte if k["durum"] in ("cokme", "altyapi_cokme")]
    gc = [k for k in gercek if k["durum"] in ("cokme", "altyapi_cokme")]
    if not sc:
        hukum = "uretilemedi"
    elif not gc:
        hukum = "lab-olgusu" if all(k["durum"] == "temiz" for k in gercek) else "belirsiz"
    elif {_konum_kisa(k["konum"]) for k in gc} & {_konum_kisa(k["konum"]) for k in sc}:
        hukum = "gercek"
    else:
        hukum = "farkli-konum"
    return {"dizi": os.path.basename(dizi_yolu), "hukum": hukum, "sahte": sahte, "gercek": gercek,
            "ozet": "sahte %d/%d çöktü, gerçek %d/%d çöktü" % (len(sc), len(sahte), len(gc), len(gercek))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--insa", required=True, help="Open5GS derleme dizini (build-lab)")
    ap.add_argument("--mongod", required=True, help="mongod ya da ferretdb ikilisi")
    ap.add_argument("--tekrar", type=int, default=2)
    ap.add_argument("dizi", nargs="+", help="AmfLab dizi JSON dosyaları (çökme girdileri depoya konmaz)")
    a = ap.parse_args()
    from fivegent.lab import amf_lab      # noqa: E402  (özellik denetimi)
    if "gercek_upf" not in inspect.signature(amf_lab.AmfLab.__init__).parameters:
        print("Bu lab sürümünde gerçek UPF desteği yok (AmfLab(gercek_upf=...)).", file=sys.stderr)
        return 2
    for d in a.dizi:
        print(json.dumps(kapi(a.insa, a.mongod, d, a.tekrar), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.abspath(KOK))
    sys.exit(main())
