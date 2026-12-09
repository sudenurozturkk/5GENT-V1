#!/usr/bin/env python3
"""Canlı AMF bulgu kapıları (modelsiz, deterministik): taramanın sonuc.json'daki her çökme/kilitlenme adayını
yeniden üretir ve sınıflandırır. Karar modelin özetine değil süreç çıktısına dayanır.

  K1c : aynı dizi TAZE AMF sürecinde 2 kez oynatılır; ikisinde de aynı durum ve aynı suçlu konum (2/2).
  K2c : suçlu konum hedef KAYNAK ağacında (src/ ya da lib/ altında gerçekten var olan dosya; sistem kitaplığı değil);
        sınıf bellek-güvenliği / tanımsız-davranış / ağdan erişilebilir assert (uzaktan DoS) / kilitlenme;
        ve yığında bir AĞ GİRİŞ işleyicisi (NGAP alımı ya da NGAP/NAS işleyici zinciri) bulunur.
  F   : (isteğe bağlı) yamalı derleme verilirse aynı dizi yamalı AMF'de de oynatılır; yamasızda çöküp yamalıda
        çökmemesi beklenir (yamasız/yamalı farklılık).
Kapılardan geçen aday "dogrulandi-yamasiz" (F de geçtiyse "dogrulandi-farklilik") olur; upstream'e bildirilmez.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import amf_lab   # noqa: E402

# Yığında aranacak ağ giriş işlevleri (usrsctp alımından NGAP/NAS işleyicilerine)
GIRIS = (r"^ngap_recv_handler$", r"^ngap_recv_upcall$", r"^amf_state_operational$", r"^ngap_state_operational$",
         r"^ngap_handle_\w+", r"^gmm_state_\w+", r"^gmm_handle_\w+", r"^ogs_ngap_decode$", r"^ogs_nas_5gs_decode\w*",
         r"^nas_5gs_security_decode$", r"^amf_nas_security_decode$", r"^ngap_send_to_nas$", r"^amf_nsmf_\w+",
         r"^amf_namf_\w+", r"^gmm_state_exception$")
SINIFLAR = ("bellek-guvenligi", "tanimsiz-davranis", "uzaktan-dos")


def hedefte(konum, kaynak):
    k = (konum or "").split(":")[0]
    if not k or k.startswith(("/usr/", "/lib/", "/lib64/")):
        return False
    m = None
    for m in re.finditer(r"(?:^|/)((?:lib|src)/[\w.\-]+/[^:]+)", k):
        pass
    return bool(m) and os.path.isfile(os.path.join(kaynak, m.group(1)))


def ag_girisi(cerceveler):
    for fn in cerceveler or []:
        for d in GIRIS:
            if re.match(d, fn or ""):
                return fn
    return None


def kapilar(lab, aday, kaynak, yamali_lab=None):
    """aday: tarama sonuc.json bulgusu ({ad, durum, siniflandirma, dizi}). Dönüş: kapı kaydı."""
    s = aday.get("siniflandirma") or {}
    b = {"ad": aday["ad"], "durum": aday["durum"], "nf": aday.get("nf"), "konum": s.get("kaynak_konum"), "asamalar": []}
    tekrar = [lab.dizi_calistir(aday["dizi"], taze=True) for _ in range(2)]
    ayni = all(t["durum"] == aday["durum"] and (t.get("siniflandirma") or {}).get("kaynak_konum") == s.get("kaynak_konum")
               for t in tekrar)
    b["asamalar"].append({"K1c": "taze süreçte 2/2 yeniden üretildi" if ayni else
                          "yeniden üretilemedi: %s" % [(t["durum"], (t.get("siniflandirma") or {}).get("kaynak_konum"))
                                                        for t in tekrar]})
    if not ayni:
        b["sonuc"] = "elendi:K1c"
        return b
    if aday["durum"] == "kilitlenme":
        b["sinif"] = "dos-kilitlenme"
        b["asamalar"].append({"K2c": "süreç yaşıyor ama yeni SCTP derneğinde NG Setup'a yanıt yok"})
    else:
        kat, konum = s.get("kategori"), s.get("kaynak_konum")
        if not hedefte(konum, kaynak):
            b["sonuc"] = "elendi:K2c"
            b["asamalar"].append({"K2c": "suçlu konum hedef kodda değil: %s" % konum})
            return b
        if kat == "iddia-abort":
            kat = "uzaktan-dos"
        if kat not in SINIFLAR:
            b["sonuc"] = "elendi:K2c"
            b["asamalar"].append({"K2c": "sınıf dışı: %s" % kat})
            return b
        giris = ag_girisi(s.get("cerceveler"))
        if not giris:
            b["sonuc"] = "elendi:K2c"
            b["asamalar"].append({"K2c": "yığında ağ giriş işleyicisi yok"})
            return b
        b["sinif"] = kat
        b["asamalar"].append({"K2c": "%s, konum %s; ağ girişi: N2/NGAP (yığında: %s)" % (kat, konum, giris)})
    b["sonuc"] = "dogrulandi-yamasiz"
    if yamali_lab is not None:
        y = [yamali_lab.dizi_calistir(aday["dizi"], taze=True) for _ in range(2)]
        temiz = all(t["durum"] == "temiz" for t in y)
        b["asamalar"].append({"F": "yamalıda 2/2 temiz" if temiz else "yamalıda da: %s" % [t["durum"] for t in y]})
        b["sonuc"] = "dogrulandi-farklilik" if temiz else "elendi:F"
    return b


def main():
    ap = argparse.ArgumentParser(description="Canlı AMF bulgu kapıları")
    ap.add_argument("--sonuc", required=True, help="amf_tarama sonuc.json")
    ap.add_argument("--insa", required=True)
    ap.add_argument("--kaynak", required=True)
    ap.add_argument("--yamali-insa", default=None)
    ap.add_argument("--mongod", default=None)
    ap.add_argument("--calisma", default="/tmp/amf-kapilar")
    a = ap.parse_args()
    adaylar = json.load(open(a.sonuc))["bulgular"]
    lab = amf_lab.AmfLab(a.insa, os.path.join(a.calisma, "yamasiz"), a.mongod)
    lab.altyapi_baslat()
    ylab = None
    if a.yamali_insa:
        ylab = amf_lab.AmfLab(a.yamali_insa, os.path.join(a.calisma, "yamali"), a.mongod)
        ylab.surecler = lab.surecler      # aynı altyapı
    gorulen, out = set(), []
    for ad in adaylar:
        anahtar = (ad["durum"], (ad.get("siniflandirma") or {}).get("kaynak_konum"))
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        out.append(kapilar(lab, ad, a.kaynak, ylab))
        print(json.dumps(out[-1], ensure_ascii=False), flush=True)
    lab.durdur(hepsi=True)
    json.dump(out, open(os.path.join(a.calisma, "kapilar.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
