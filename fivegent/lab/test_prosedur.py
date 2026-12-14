#!/usr/bin/env python3
"""Durumlu prosedür üreteci (fivegent/lab/prosedur.py) testleri: lab gerektirmez.

  P1 Her sınıf dizi üretir, adlar tekildir, adımlar sözlüktür ve her dizide NG Setup vardır
  P2 Dondurulan her NF aynı dizide çözülür; AMF hiç dondurulmaz
  P3 SBI adımları yalnız lab içi (127.0.0.x) NF'leri hedefler
  P4 Geçiş haritası: boş kayıtta sıfır, örnek kayıtta sayım tutarlı
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
try:
    from fivegent.lab import prosedur
    from fivegent.lab.amf_lab import ADRES
    VAR = True
except ImportError as e:        # pycrate / cryptography yoksa
    VAR, NEDEN = False, str(e)

GECTI = KALDI = 0


def onay(kosul, ad):
    global GECTI, KALDI
    if kosul:
        GECTI += 1
    else:
        KALDI += 1
        print("  KALDI:", ad)


def main():
    if not VAR:
        print("ATLANDI: bağımlılık yok (%s)" % NEDEN)
        return 0
    hepsi = []
    for s in prosedur.SINIFLAR:
        d = prosedur.diziler([s])
        onay(len(d) > 0, "P1 %s dizi üretir" % s)
        onay(all(ad.startswith(s + "|") for ad, _ in d), "P1 %s ad öneki" % s)
        hepsi += d
    adlar = [ad for ad, _ in hepsi]
    onay(len(adlar) == len(set(adlar)), "P1 adlar tekil (%d/%d)" % (len(set(adlar)), len(adlar)))
    onay(all(isinstance(a, dict) and "ileti" in a for _, dz in hepsi for a in dz), "P1 adımlar sözlük + ileti")
    onay(all(any(a["ileti"] == "ng_setup" for a in dz) for _, dz in hepsi), "P1 her dizide NG Setup var")
    onay(all(len(dz) <= 40 for _, dz in hepsi), "P1 dizi boyu sınırlı")
    for ad, dz in hepsi:
        donuk = set()
        for a in dz:
            if a["ileti"] == "nf_dondur":
                donuk.add(a["nf"])
            elif a["ileti"] == "nf_coz":
                donuk.discard(a["nf"])
        if donuk or any(a.get("nf") == "amf" for a in dz if a["ileti"].startswith("nf_")):
            onay(False, "P2 %s: çözülmeyen/izinsiz NF %s" % (ad, donuk))
            break
    else:
        onay(True, "P2")
    sbi = [a for _, dz in hepsi for a in dz if a["ileti"] == "sbi"]
    onay(len(sbi) > 0 and all(a.get("nf") in ADRES and ADRES[a["nf"]].startswith("127.0.0.") for a in sbi), "P3 SBI hedefleri lab içi")
    with tempfile.TemporaryDirectory() as t:
        yol = os.path.join(t, "kayit.jsonl")
        open(yol, "w").close()
        h, satirlar = prosedur.gecis_haritasi(yol)
        onay(h == {} and satirlar == [], "P4 boş kayıt")
        with open(yol, "w") as f:
            for ad, _ in hepsi[:5]:
                f.write(json.dumps({"ad": ad, "durum": "temiz", "yanitlar": []}) + "\n")
        h, satirlar = prosedur.gecis_haritasi(yol)
        onay(len(satirlar) == 5 and sum(d["dizi"] for x in h.values() for d in x.values()) == 5, "P4 örnek kayıt")
        onay("| Sınıf |" in prosedur.harita_tablosu(h), "P4 tablo")
    print("prosedur: %d geçti, %d kaldı (%d dizi)" % (GECTI, KALDI, len(hepsi)))
    return 1 if KALDI else 0


if __name__ == "__main__":
    sys.exit(main())
