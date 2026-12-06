#!/usr/bin/env python3
"""Kıyas sonrası kapı yeniden değerlendirmesi: 'bulundu' (farklılık ölçütünü sağlayan) her hatanın ilk dizisini, GÜNCEL kapı kodu
(K1c, K2c, bağımsız denetçi + D2) ile aynı düzeltme öncesi anlık görüntüde yeniden değerlendirir. Kıyas koşumu sırasında kapı
kodunda bulunup düzeltilen hata (K2c göreli yol) yüzünden yanlış elenen bulguların durumunu açıkça raporlamak için.
Kullanım: python3 kapi_yeniden.py /tmp/kiyas/kosu [kume_pfcp_v0.json]"""
import glob
import json
import os
import sys

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, KOK)
from fivegent.ajan.llm import YedekliLLM, Butce            # noqa: E402
from fivegent.ajan.araclar import profil_yukle             # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator          # noqa: E402
from fivegent.ajan.roller import ROLLER                    # noqa: E402
from fivegent.lab.canli_operasyon import LabKutusu, CanliOperasyon  # noqa: E402
from fivegent.lab.nf import CanliNF                        # noqa: E402
from fivegent.kiyas import anlik, referans                 # noqa: E402

PROFIL = os.path.join(KOK, "fivegent", "ajan", "profiller", "open5gs-ubsan.json")


def main():
    kok = sys.argv[1]
    sonuc = []
    for pj in sorted(glob.glob(os.path.join(kok, "*_r*", "puan.json"))):
        p = json.load(open(pj))
        bul = [d for d in p["degerlendirme"] if d["once"] in ("cokme", "kilitlenme") and d["sonra"] == "temiz"]
        if not bul:
            continue
        cal = os.path.dirname(pj)
        dizi = json.load(open(os.path.join(cal, "cokme_dizileri.json")))[bul[0]["dizi_id"]]["dizi"]
        a = anlik.kur(referans.DEPO, p["once_surum"], referans.KIYAS)
        profil = dict(profil_yukle(PROFIL), kaynak=a["kaynak"])
        yd = os.path.join(cal, "kapi_yeniden")
        nf = CanliNF(a["upf"], os.path.join(yd, "nf"), adres="127.0.240.7", cp_adres="127.0.240.8", metrik=39240, tun="ogstun240")
        nf.zaman = 1000000000
        butce = Butce(400000)
        den = YedekliLLM(["qwen3.8-flash-next", "deepseek-v4.1-flash"], butce=butce)
        llm = {r: den for r in ROLLER}
        kutu = LabKutusu(profil["kaynak"], profil["insa"], yd, profil=profil, nf=nf)
        ork = Orkestrator(llm, kutu, yd, butce=butce)
        ozet = kutu.canli_dizi_dene(dizi)
        b = CanliOperasyon(ork, nf)._kapilar(ozet["dizi_id"]) if ozet["durum"] in ("cokme", "kilitlenme") else {"sonuc": "yeniden üretilemedi"}
        nf.durdur()
        k = {"id": p["id"], "dizi_id": bul[0]["dizi_id"], "kosu_sirasindaki_kapi": bul[0]["kapi_sonucu"], "yeniden_kapi": b.get("sonuc"),
             "sinif": b.get("sinif"), "asamalar": [{k_: (v_ if not isinstance(v_, dict) else {x: v_.get(x) for x in ("karar", "neden", "etki_erisim")})
                                                    for k_, v_ in a_.items()} for a_ in b.get("asamalar", [])]}
        p["kapi_yeniden"] = k
        json.dump(p, open(pj, "w"), ensure_ascii=False, indent=1)
        sonuc.append(k)
        print(json.dumps({x: k[x] for x in ("id", "kosu_sirasindaki_kapi", "yeniden_kapi", "sinif")}, ensure_ascii=False), flush=True)
    json.dump(sonuc, open(os.path.join(kok, "kapi_yeniden.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
