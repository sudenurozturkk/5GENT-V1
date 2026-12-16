#!/usr/bin/env python3
"""Canlı UPF'e karşı PFCP mantık taraması (modelsiz): eşler arası ve durum sırası sondaj dizilerini gönderir, her diziyi
mantık kâhininden geçirir; ihlal varsa mantık kapısı (K1m: taze süreçte 2/2) karar verir.

Kapsam: yalnız bu kum havuzunda, 127.0.0.x üzerinde kendi başlattığımız UPF süreci. Gerçek ağa dokunulmaz.
Sondaj dizileri bildirimseldir (JSON); çökme girdisi niteliğinde değildir, yine de çıktı koşum dizininde kalır.

Kullanım:
  python3 fivegent/kahin/pfcp_canli.py --ikili <open5gs-upfd> --calisma /tmp/kahin_canli [--dizi-dosyasi ek.json]
"""
import argparse
import json
import os
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.kahin.kapi import mantik_kapisi, pfcp_degerlendir  # noqa: E402
from fivegent.kahin.motor import Kahin                            # noqa: E402


def _ip_hex(ip):
    return socket.inet_aton(ip).hex()


def sondaj_dizileri(a="127.0.0.8", b="127.0.0.49"):
    """(ad, beklenen_kurallar, dizi). beklenen: dizinin hedeflediği kural(lar); 'kontrol' = ihlal beklenmez."""
    asA, asB = {"sablon": "assoc_setup"}, {"sablon": "assoc_setup", "cp": b}
    estA = {"sablon": "sess_est", "parametre": {"cp_seid": 7, "ue_ip": "10.45.0.9"}}
    fseid_A = "02" + struct.pack("!Q", 7).hex() + _ip_hex(a)          # V4 bayrağı + A'nın CP SEID'i + A'nın adresi
    return [
        ("kontrol-yasam-dongusu", ["kontrol"], [asA, estA, {"sablon": "sess_mod"}, {"sablon": "sess_del"}]),
        ("kontrol-ayni-es-fseid-tekrar", ["kontrol"], [asA, estA, estA, {"sablon": "sess_del"}]),
        ("es-arasi-degisiklik", ["K-PFCP-01"], [asA, estA, asB, {"sablon": "sess_mod", "cp": b, "seid": "es:" + a},
                                                 {"sablon": "sess_mod"}]),
        ("es-arasi-silme", ["K-PFCP-01"], [asA, estA, asB, {"sablon": "sess_del", "cp": b, "seid": "es:" + a},
                                            {"sablon": "sess_mod"}]),
        ("es-arasi-derneksiz-silme", ["K-PFCP-01", "K-PFCP-02"], [asA, estA, {"sablon": "sess_del", "cp": b, "seid": "es:" + a}]),
        ("derneksiz-kurulum", ["K-PFCP-02"], [{"sablon": "sess_est", "cp": b, "parametre": {"cp_seid": 3}}]),
        ("silme-sonrasi-erisim", ["K-PFCP-03"], [asA, estA, {"sablon": "sess_del"}, {"sablon": "sess_mod"},
                                                  {"sablon": "sess_del"}]),
        ("fseid-devralma", ["K-PFCP-04"], [asA, estA, asB,
                                           {"sablon": "sess_est", "cp": b, "parametre": {"cp_seid": 7, "ue_ip": "10.45.0.20"},
                                            "mutasyon": [{"islem": "ie_deger", "yol": ["f_seid"], "hex": fseid_A}]},
                                           {"sablon": "sess_mod", "seid": "es:" + a}]),
        ("ue-ip-devralma", ["K-PFCP-05"], [asA, estA, asB,
                                           {"sablon": "sess_est", "cp": b, "parametre": {"cp_seid": 11, "ue_ip": "10.45.0.9"}}]),
        ("kontrol-ayni-guncelleme-iki-kez", ["kontrol"], [asA, estA, {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}},
                                                          {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}}]),
        ("reddedilen-tekrar-kurulum", ["K-PFCP-07"], [
            asA, estA, {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}},
            dict(estA, mutasyon=[{"islem": "ie_sil", "yol": ["create_pdr", "pdi"]}]),
            {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}}]),
        ("kontrol-yeni-pdr-benzersiz", ["kontrol"], [asA, estA, {"sablon": "sess_mod", "parametre": {"yeni_pdr": [2]}}]),
        ("yinelenen-pdr-kurulumda", ["K-PFCP-08"], [asA, dict(estA, parametre=dict(estA["parametre"], pdr_idler=[1, 1]))]),
        ("yinelenen-pdr-degisiklikte", ["K-PFCP-08"], [asA, estA, {"sablon": "sess_mod", "parametre": {"yeni_pdr": [1]}}]),
        # UP SEID'ler Open5GS'te rastgele havuzdan gelir (8 Aralık ölçümü: 237, 13, 101): tahmin dizisi deterministik değildir;
        # bu dizi yalnız "kurulmamış SEID'e erişim reddediliyor mu" sorusunun en basit halidir.
        ("tahmin-seid-bos", ["K-PFCP-06"], [asA, {"sablon": "sess_mod", "seid": 1}, {"sablon": "sess_del", "seid": 2}]),
    ]


def main():
    ap = argparse.ArgumentParser(description="Canlı UPF'e karşı PFCP mantık taraması (mantık kâhini + K1m kapısı)")
    ap.add_argument("--ikili", required=True)
    ap.add_argument("--calisma", required=True)
    ap.add_argument("--etiket", default="", help="rapor başlığı için hedef sürüm etiketi")
    ap.add_argument("--dizi-dosyasi", default=None, help="ek diziler: [{ad, beklenen, dizi}] JSON")
    ap.add_argument("--adres", default="127.0.0.7")
    ap.add_argument("--cp-adres", default="127.0.0.8")
    ap.add_argument("--ikinci-cp", default="127.0.0.49")
    ap.add_argument("--metrik", type=int, default=9090)
    ap.add_argument("--tun", default="ogstun")
    ap.add_argument("--tekrar", type=int, default=2)
    ap.add_argument("--zaman", type=int, default=None, help="Recovery Time Stamp (eski sürümler 2^31 üstünde UBSan ile durur)")
    a = ap.parse_args()
    from fivegent.lab.nf import CanliNF
    os.makedirs(a.calisma, exist_ok=True)
    nf = CanliNF(a.ikili, os.path.join(a.calisma, "nf"), adres=a.adres, cp_adres=a.cp_adres, metrik=a.metrik, tun=a.tun)
    nf.zaman = a.zaman
    kahin = Kahin(protokoller=["PFCP"])
    liste = sondaj_dizileri(a.cp_adres, a.ikinci_cp)
    if a.dizi_dosyasi:
        liste += [(d["ad"], d.get("beklenen") or [], d["dizi"]) for d in json.load(open(a.dizi_dosyasi))]
    sonuclar, t = [], time.time()
    try:
        for ad, beklenen, dizi in liste:
            r = nf.dizi_calistir(dizi, taze=True)
            s, bilgi = pfcp_degerlendir(kahin, dizi, r, ad, a.cp_adres)
            kayit = {"ad": ad, "beklenen": beklenen, "durum": r["durum"],
                     "yanitlar": ["%s:%s" % ((x.get("yanit") or {}).get("ad") or "yok", (x.get("yanit") or {}).get("cause"))
                                  if not x.get("hata") else "HATA:" + x["hata"] for x in r.get("adimlar", [])],
                     "kahin": s.ozet(), "atlanan": bilgi["atlanan"]}
            if s.ihlaller:
                kayit["kapi"] = mantik_kapisi(lambda d: nf.dizi_calistir(d, taze=True), dizi, kahin, ilk=r, tekrar=a.tekrar,
                                              dizi_id=ad, varsayilan_cp=a.cp_adres)
            sonuclar.append(kayit)
            print("%-32s %-9s %-60s %s" % (ad, r["durum"], " ".join(kayit["yanitlar"])[:60],
                                            (kayit.get("kapi") or {}).get("karar", s.ozet())), flush=True)
    finally:
        nf.durdur()
    ozet = {"etiket": a.etiket, "ikili": a.ikili, "dizi": len(sonuclar), "sure_sn": round(time.time() - t),
            "bulundu": [x["ad"] for x in sonuclar if (x.get("kapi") or {}).get("karar") == "bulundu"],
            "tarih": time.strftime("%Y-%m-%d %H:%M"), "sonuclar": sonuclar}
    json.dump(ozet, open(os.path.join(a.calisma, "kahin_canli.json"), "w"), ensure_ascii=False, indent=1)
    print("bulundu: %s (%d dizi, %d sn)" % (ozet["bulundu"] or "yok", ozet["dizi"], ozet["sure_sn"]))


if __name__ == "__main__":
    main()
