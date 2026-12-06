#!/usr/bin/env python3
"""Öğrenme sırasında görülen çökmeyi en küçük tetikleyiciye indirger ve 5GENT dizisine çevirir.

Çökme ya tek kelimede (gerçek sıfırlamayla) ya da süreç geçmişine bağlı (sanal sıfırlamada önceki sorguların bıraktığı
genel durum) olabilir. Küçültme: taze süreçte [geçmiş kelimeleri..., çöken kelime] sırayla (her kelime ayrı CP eşinden)
oynatılır; ddmin ile en az kelime kümesi, sonra her kelimede en az harf aranır. Her deneme taze süreçtir.
Çıktı: en küçük kelime listesi + aynı tetikleyicinin `canli_dizi_dene` / kapılar / kıyas biçiminde dizisi (çok CP eşli).

Kullanım: python3 kucult.py /tmp/ogrenme/<koşum>/ozet.json [--en-cok 1]
"""
import json
import os
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ogrenme.pfcp_sul import PfcpSUL     # noqa: E402


class Oynatici:
    def __init__(self, ikili, adres="127.0.244.7", cp_on="127.244", metrik=39244, tun="ogsk244"):
        self.args = dict(adres=adres, cp_on=cp_on, metrik=metrik, tun=tun)
        self.ikili = ikili
        self.deneme = 0

    def coker_mi(self, kelimeler, imza=None):
        """Taze süreçte kelimeleri sırayla oynatır; son kelimede (ya da herhangi birinde) çökme var mı, konumu imzayla aynı mı."""
        self.deneme += 1
        s = PfcpSUL(self.ikili, tempfile.mkdtemp(prefix="kucult_"), yeniden_baslat_her=0, **self.args)
        try:
            s.nf.baslat()
            for w in kelimeler:
                s.query(tuple(w))
                if s.cokmeler:
                    break
        finally:
            s.kapat()
        if not s.cokmeler:
            return False
        konum = s.cokmeler[0][1].get("kaynak_konum")
        return imza is None or str(konum) == str(imza)


def ddmin(ogeler, sinama):
    """Zeller'in ddmin'i: sinama(alt_liste) True kalan en küçük alt listeyi döndürür (1-minimal)."""
    n = 2
    while len(ogeler) >= 2:
        parca = max(1, len(ogeler) // n)
        altlar = [ogeler[i:i + parca] for i in range(0, len(ogeler), parca)]
        azaldi = False
        for i, alt in enumerate(altlar):
            tumleyen = [x for j, a in enumerate(altlar) if j != i for x in a]
            if sinama(alt):
                ogeler, n, azaldi = alt, 2, True
                break
            if sinama(tumleyen):
                ogeler, n, azaldi = tumleyen, max(n - 1, 2), True
                break
        if not azaldi:
            if n >= len(ogeler):
                break
            n = min(len(ogeler), n * 2)
    return ogeler


def kucult(ikili, cokme, imza=None, oynatici=None):
    o = oynatici or Oynatici(ikili)
    imza = imza or cokme["siniflandirma"].get("kaynak_konum")
    gecmis = [list(w) for w in cokme.get("surec_gecmisi") or []]
    son = list(cokme["kelime"])
    # 1) yalnız çöken kelime yeterli mi? (2 deneme: deterministik mi)
    if o.coker_mi([son], imza) and o.coker_mi([son], imza):
        kelimeler = [son]
    else:
        tam = gecmis + [son]
        if not o.coker_mi(tam, imza):
            return {"yeniden_uretilemedi": True, "deneme": o.deneme}
        # kelime düzeyinde ddmin (son kelime hep sonda kalsın)
        oncekiler = ddmin(gecmis, lambda alt: o.coker_mi(alt + [son], imza)) if gecmis else []
        kelimeler = oncekiler + [son]
    # 2) harf düzeyinde: her kelimeden harf atmayı dene (önek davranışı korunsun diye tek tek)
    for i in range(len(kelimeler)):
        w = list(kelimeler[i])
        j = 0
        while j < len(w) and len(w) > 1:
            aday = w[:j] + w[j + 1:]
            deneme = kelimeler[:i] + [aday] + kelimeler[i + 1:]
            if o.coker_mi(deneme, imza):
                w = aday
                kelimeler = deneme
            else:
                j += 1
    tekrar = sum(o.coker_mi(kelimeler, imza) for _ in range(2))
    return {"kelimeler": kelimeler, "imza": imza, "tekrar_2de": tekrar, "deneme": o.deneme}


def diziye_cevir(kelimeler, cp_on="127.0.30"):
    """Kelime listesini 5GENT dizisine çevirir: her kelime ayrı bir CP eşi (127.0.30.<10+i>); adımlar canli_dizi_dene /
    referans.kos biçiminde. Oturumlu mesajların SEID'i ve G-PDU TEID'i dizi_calistir'ın eş başına durumundan gelir."""
    import struct as _st
    dizi = []
    for i, w in enumerate(kelimeler):
        cp = "%s.%d" % (cp_on, 10 + i)
        k = 0
        for h in w:
            if h == "ASSOC":
                dizi.append({"sablon": "assoc_setup", "cp": cp})
            elif h == "HB":
                dizi.append({"sablon": "heartbeat", "cp": cp})
            elif h == "REL":
                import socket as _so
                from fivegent.lab import pfcp as _p
                dizi.append({"sablon": "ham", "cp": cp, "ham_hex": _p.mesaj_kodla(9, [_p.ie(_p.IE["node_id"], b"\x00" + _so.inet_aton(cp))], 1).hex()})
            elif h.startswith("EST"):
                k += 1
                p = {"cp_seid": k, "ue_ip": "10.45.%d.%d" % (100 + i, k)}
                adim = {"sablon": "sess_est", "cp": cp, "parametre": p}
                if h == "EST_OHC4":
                    p["ohc_ip"] = "127.0.0.99"
                elif h == "EST_OHC6":
                    p["ohc_ip"] = "2001:db8::1"
                elif h == "EST_RST":
                    adim["mutasyon"] = [{"islem": "ie_ekle", "yol": [], "tip": "pfcpsereq_flags", "hex": "01"},
                                        {"islem": "ie_deger", "yol": ["create_pdr", "pdi", "f_teid"],
                                         "hex": "01" + _st.pack("!I", 0x20000 + i * 16 + k).hex() + "@UPF"}]
                dizi.append(adim)
            elif h in ("MOD", "MOD_OHC6"):
                dizi.append({"sablon": "sess_mod", "cp": cp, "parametre": {"ohc_ip": "2001:db8::1"} if h == "MOD_OHC6" else {}})
            elif h == "DEL":
                dizi.append({"sablon": "sess_del", "cp": cp})
            elif h == "GPDU":
                dizi.append({"sablon": "gtpu", "cp": cp, "parametre": {"tur": "gpdu"}})
    return dizi


def upf_adresli(dizi, upf):
    """EST_RST'nin F-TEID'indeki @UPF yer tutucusunu oynatılacak UPF adresiyle doldurur."""
    import copy as _c
    import socket as _so
    d = _c.deepcopy(dizi)
    for a in d:
        for m in a.get("mutasyon") or []:
            if "@UPF" in str(m.get("hex", "")):
                m["hex"] = m["hex"].replace("@UPF", _so.inet_aton(upf).hex())
    return d


def __main():
    ozet = json.load(open(sys.argv[1]))
    en_cok = int(sys.argv[sys.argv.index("--en-cok") + 1]) if "--en-cok" in sys.argv else 3
    tekil = {}
    for c in ozet.get("cokmeler", []):
        tekil.setdefault(str(c["siniflandirma"].get("kaynak_konum")), c)
    sonuc = []
    for imza, c in list(tekil.items())[:en_cok]:
        r = kucult(ozet["ikili"], c, imza)
        r["siniflandirma"] = c["siniflandirma"]
        sonuc.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    json.dump(sonuc, open(os.path.join(os.path.dirname(sys.argv[1]), "kucultulmus.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    __main()
