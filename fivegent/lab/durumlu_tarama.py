"""Kural tabanlı DURUMLU mutasyon taraması (modelsiz): geçerli PFCP yaşam döngüsünün her adımında, her IE yoluna
yapılandırılmış mutasyonlar uygular ve canlı UPF'e gönderir. Böylece parser'ın ötesindeki DURUM makinesi
(oturum kurulmuşken değişiklik/silme işleyicileri) de denenir.

Her deneme kayda okunur bir DİZİ'dir (şablon + mutasyon listesi); çökme olursa aynı dizi taze süreçte yeniden
oynatılarak doğrulanır (canlı K1). Ham çökme girdisi depoya girmez; dizi tanımı (JSON) yeterlidir.
"""
import argparse
import copy
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import pfcp            # noqa: E402
from fivegent.lab.nf import CanliNF      # noqa: E402

YASAM = [{"sablon": "assoc_setup"},
         {"sablon": "sess_est", "parametre": {"cp_seid": 7, "ue_ip": "10.45.0.9"}},
         {"sablon": "sess_mod"},
         {"sablon": "sess_del"}]


def yollar(ies, onek=()):
    """IE ağacındaki tüm adreslenebilir yollar (her düzeyde türün ilk geçtiği yer)."""
    out, gorulen = [], set()
    for x in ies:
        if x["tip"] in gorulen:
            continue
        gorulen.add(x["tip"])
        y = list(onek) + [x["tip"]]
        out.append((y, x))
        if x.get("alt") is not None:
            out += yollar(x["alt"], y)
    return out


def mutasyonlar(ies):
    """Bir mesajın IE ağacı için mutasyon listesi (her biri tek mutasyonluk liste)."""
    out = []
    for yol, d in yollar(ies):
        out.append([{"islem": "ie_sil", "yol": yol}])
        out.append([{"islem": "cogalt", "yol": yol}])
        if d.get("alt") is None:
            v = d.get("deger", b"")
            out.append([{"islem": "ie_deger", "yol": yol, "hex": ""}])
            if len(v) > 1:
                out.append([{"islem": "ie_deger", "yol": yol, "hex": v[:len(v) // 2].hex()}])
            out.append([{"islem": "ie_deger", "yol": yol, "hex": (v + b"\xff" * 8).hex()}])
            out.append([{"islem": "ie_deger", "yol": yol, "hex": ("ff" * max(1, len(v)))}])
            out.append([{"islem": "uzunluk_boz", "yol": yol, "uzunluk": len(v) + 1}])
        else:
            out.append([{"islem": "uzunluk_boz", "yol": yol, "uzunluk": 0}])
            n = len(pfcp.ie_kodla(d)) - 4
            out.append([{"islem": "uzunluk_boz", "yol": yol, "uzunluk": n + 3}])
            out.append([{"islem": "uzunluk_boz", "yol": yol, "uzunluk": max(0, n - 3)}])
    return out


def durum_dizileri():
    """Sıra/durum ihlalleri: oturumsuz değişiklik, çift kurulum, çift silme, derneksiz oturum, yanlış SEID."""
    a, e, m, d = YASAM
    return [
        ("derneksiz-oturum", [e, m, d]),
        ("oturumsuz-degisiklik", [a, m, d]),
        ("cift-kurulum", [a, e, e, m, d, d]),
        ("cift-silme", [a, e, d, d, m]),
        ("silme-sonra-degisiklik", [a, e, d, m]),
        ("yanlis-seid", [a, e, dict(m, seid=0xdeadbeef), dict(d, seid=0)]),
        ("cift-dernek", [a, a, e, a, m, d]),
    ]


def diziler(adimlar=(0, 1, 2)):
    """Yaşam döngüsünün seçilen adımına mutasyon uygulanmış diziler: (ad, dizi)."""
    out = list(durum_dizileri())
    for i in adimlar:
        tip, ies = pfcp.sablon(YASAM[i]["sablon"], YASAM[i].get("parametre") or {})
        for mut in mutasyonlar(ies):
            dizi = copy.deepcopy(YASAM)
            dizi[i]["mutasyon"] = mut
            ad = "%s:%s:%s" % (YASAM[i]["sablon"], mut[0]["islem"], "/".join(str(t) for t in mut[0]["yol"]))
            if mut[0].get("hex") is not None:
                ad += "=%dB" % (len(mut[0]["hex"]) // 2)
            if mut[0].get("uzunluk") is not None:
                ad += "~%d" % mut[0]["uzunluk"]
            out.append((ad, dizi))
        # mesaj kesme (başlık + IE sınırlarının ortası)
        uz = len(pfcp.adim_kodla(YASAM[i], 1, {"up_seid": 1}))
        for k in sorted({8, 12, 16, 20, uz // 2, uz - 1}):
            if 0 < k < uz:
                dizi = copy.deepcopy(YASAM)
                dizi[i]["kes"] = k
                out.append(("%s:kes@%d" % (YASAM[i]["sablon"], k), dizi))
    return out


def tara(nf, liste, kayit, en_cok=None, taze_her=False, yenile=None):
    """Diziyi sırayla gönderir. Süreç ancak çökme/kilitlenmeden sonra (ya da taze_her) yeniden başlatılır.
    yenile=N: her N dizide bir süreç temiz kapatılıp başlatılır (kapsam ölçümünde profil diske yazılsın; çöken süreç
    profil yazmadığı için aksi halde son yeniden başlatmadan beri biriken kapsam kaybolur)."""
    bulgular, n, onceki = [], 0, None
    for ad, dizi in liste[:en_cok]:
        n += 1
        if yenile and n % yenile == 0:
            nf.baslat()
        r = nf.dizi_calistir(dizi, taze=taze_her)
        olay = {"n": n, "ad": ad, "durum": r["durum"],
                "yanitlar": [(a.get("yanit") or {}).get("cause_ad") or (a.get("yanit") or {}).get("ad") or a.get("hata")
                             for a in r.get("adimlar", [])]}
        if r["durum"] in ("cokme", "kilitlenme"):
            olay["siniflandirma"] = r.get("siniflandirma")
            olay["ozet"] = (r.get("ozet") or "")[:1500]
            # canlı K1: aynı dizi TAZE süreçte yeniden oynatılır
            r2 = nf.dizi_calistir(dizi, taze=True)
            s1, s2 = (r.get("siniflandirma") or {}), (r2.get("siniflandirma") or {})
            olay["k1"] = r2["durum"] == r["durum"] and s1.get("kaynak_konum") == s2.get("kaynak_konum")
            olay["dizi"] = dizi
            if not olay["k1"] and onceki:
                # Geç ölüm atfı (29 Kasım, kör sınav K05): exit() gibi yavaş ölen yollarda süreç bir ÖNCEKİ dizide ölümcül
                # duruma girip bu dizide ölü bulunabilir. Bu dizi taze süreçte tekrarlanmıyorsa önceki dizi denenir; aynı
                # konumda çökerse bulgu ona atanır.
                r3 = nf.dizi_calistir(onceki[1], taze=True)
                s3 = r3.get("siniflandirma") or {}
                if r3["durum"] == r["durum"] and s3.get("kaynak_konum") == s1.get("kaynak_konum"):
                    olay.update(ad=onceki[0], dizi=onceki[1], k1=True, atif="onceki-dizi", gorulen_dizi=ad)
            olay["konum"] = (r.get("siniflandirma") or {}).get("kaynak_konum")
            bulgular.append(olay)
            nf.baslat()
            onceki = None                         # yeni süreç: önceki dizinin durumu taşınmaz
        else:
            onceki = (ad, dizi)
        kayit(olay)
    return bulgular, n


def main():
    ap = argparse.ArgumentParser(description="Canlı UPF üzerinde kural tabanlı durumlu PFCP mutasyon taraması")
    ap.add_argument("--ikili", default="/tmp/open5gs_fuzz_build/open5gs/build_ubsan/src/upf/open5gs-upfd")
    ap.add_argument("--calisma", default="/tmp/lab/tarama")
    ap.add_argument("--en-cok", type=int, default=None)
    ap.add_argument("--adim", default="0,1,2", help="mutasyon uygulanacak yaşam döngüsü adımları")
    ap.add_argument("--adres", default="127.0.0.7"); ap.add_argument("--cp-adres", default="127.0.0.8")
    ap.add_argument("--metrik", type=int, default=9090); ap.add_argument("--tun", default="ogstun")
    ap.add_argument("--zaman", type=int, default=None)
    ap.add_argument("--desen", action="store_true", help="v0.1 desen kataloğu (lab/desenler.py; --kaynak gerekir)")
    ap.add_argument("--desen-siniflar", default=None, help="virgüllü sınıf listesi ya da 'tum' (kullanıcı düzlemi dahil)")
    ap.add_argument("--desen-ek", default=None, help="ek desen dosyası (desen_yazari.py çıktısı); --desen-siniflar yok ile yalnız bunlar")
    ap.add_argument("--kaynak", default=None, help="ikiliyle aynı sürümün kaynak ağacı (desen kataloğu IE ağacını oradan okur)")
    ap.add_argument("--yanit-zaman", type=float, default=None, help="yanıt bekleme (sn); yerel ağda 0.5 yeterli")
    ap.add_argument("--kapsam-dizini", default=None, help="kapsam ölçümlü ikilide ham profillerin yazılacağı dizin")
    a = ap.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    nf = CanliNF(a.ikili, os.path.join(a.calisma, "nf"), adres=a.adres, cp_adres=a.cp_adres, metrik=a.metrik, tun=a.tun)
    nf.zaman = a.zaman
    if a.yanit_zaman:
        nf.yanit_zaman = a.yanit_zaman
    if a.kapsam_dizini:
        os.makedirs(a.kapsam_dizini, exist_ok=True)
        nf.kapsam_dizini = a.kapsam_dizini
    if a.desen:
        from fivegent.lab import desenler
        sec = desenler.SINIFLAR_TUM if a.desen_siniflar == "tum" else () if a.desen_siniflar == "yok" else (
            tuple(a.desen_siniflar.split(",")) if a.desen_siniflar else desenler.SINIFLAR)
        liste = [("%s|%s" % (sinif, ad), dizi) for sinif, ad, dizi in desenler.katalog(a.kaynak, sec)] if sec else []
        if a.desen_ek:                    # ajan desen yazarının çıktısı (bildirimsel; desen_yazari.dogrula'dan geçmiş)
            liste += [("%s|%s" % (d["sinif"], d["ad"]), d["dizi"]) for d in json.load(open(a.desen_ek))["desenler"]]
    else:
        liste = diziler(tuple(int(x) for x in a.adim.split(",")))
    print("[L] %d dizi (ikili: %s)" % (len(liste), a.ikili), flush=True)
    kf = open(os.path.join(a.calisma, "kayit.jsonl"), "w")

    def kayit(o):
        kf.write(json.dumps(o, ensure_ascii=False) + "\n"); kf.flush()
        if o["durum"] != "temiz" or o["n"] % 25 == 0:
            print("  #%d %-55s %s %s" % (o["n"], o["ad"][:55], o["durum"], o.get("siniflandirma") or ""), flush=True)

    t = time.time()
    nf.baslat()
    bulgular, n = tara(nf, liste, kayit, a.en_cok, yenile=20 if a.kapsam_dizini else None)
    nf.durdur()
    ozet = {"dizi": n, "sure_sn": round(time.time() - t), "bulgu": len(bulgular),
            "bulgular": [{k: b.get(k) for k in ("ad", "durum", "siniflandirma", "k1")} for b in bulgular]}
    json.dump({"ozet": ozet, "bulgular": bulgular}, open(os.path.join(a.calisma, "sonuc.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
