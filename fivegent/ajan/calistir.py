#!/usr/bin/env python3
"""5GENT ajan koşumu.
Örnek:
  python3 -m fivegent.ajan.calistir --kaynak /tmp/open5gs --insa /tmp/open5gs/build_fuzz \
      --calisma /tmp/fivegent_ajan --islevler ogs_fqdn_parse,ogs_pco_parse
Ortam: FIVEGENT_MODEL_UC, FIVEGENT_MODEL_ANAHTAR, FIVEGENT_MODEL_AD (rol başına --model-<rol> ile değişir).
Çökme girdileri ve harness'ler --calisma altında kalır; depoya konmaz."""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import LLM, YedekliLLM, Butce                      # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle           # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator      # noqa: E402
from fivegent.ajan.rapor import rapor                  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profil", default=None, help="hedef profili (profiller/*.json); yoksa Open5GS")
    p.add_argument("--kaynak", default=None); p.add_argument("--insa", default=None)
    p.add_argument("--butce-token", type=int, default=0, help="koşum geneli token sınırı (0: sınırsız)")
    p.add_argument("--yedek-model", default="", help="virgüllü yedek modeller (birincil düşerse)")
    p.add_argument("--calisma", required=True); p.add_argument("--islevler", required=True)
    p.add_argument("--hipotez", type=int, default=2)
    for rol in ("avci", "kanitci", "denetci", "yamaci"):
        p.add_argument("--model-" + rol, default=None)
        p.add_argument("--dusun-" + rol, action="store_true", help="bu rolde düşünme modunu aç")
    a = p.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    profil = profil_yukle(a.profil) if a.profil else None
    kaynak = a.kaynak or (profil or {}).get("kaynak"); insa = a.insa or (profil or {}).get("insa")
    if not kaynak or not insa:
        p.error("--kaynak/--insa ya da bunları içeren --profil gerekli")
    butce = Butce(a.butce_token)
    yedekler = [m for m in a.yedek_model.split(",") if m]
    llm = {rol: YedekliLLM([getattr(a, "model_" + rol) or os.environ.get("FIVEGENT_MODEL_AD")] + yedekler, butce=butce,
                           dusunme=getattr(a, "dusun_" + rol))
           for rol in ("avci", "kanitci", "denetci", "yamaci")}
    kutu = AracKutusu(kaynak, insa, a.calisma, profil=profil)
    ork = Orkestrator(llm, kutu, a.calisma, butce=butce)
    ork.kaydet({"olay": "kosum_basla", "tur": "ajan", "profil": (profil or {}).get("ad", "open5gs"), "islevler": a.islevler,
                "modeller": {r: l.model for r, l in llm.items()}})
    for islev in [x.strip() for x in a.islevler.split(",") if x.strip()]:
        t = time.time()
        try:
            k = ork.islev_isle(islev, a.hipotez)
            print("[%s] %d hipotez -> %s (%.0f sn)" % (islev, len(k["hipotezler"]),
                  ", ".join(b.get("sonuc", "?") for b in k["bulgular"]), time.time() - t), flush=True)
        except Exception as e:   # bir işlevdeki hata koşumu durdurmasın
            ork.durum["islevler"].setdefault(islev, {})["hata"] = "%s: %s" % (type(e).__name__, str(e)[:200])
            ork.kaydet({"olay": "islev_hata", "islev": islev, "hata": str(e)[:300]})
            print("[%s] HATA %s" % (islev, e), flush=True)
        ork._kaydet_durum()
    kullanim = {r: l.kullanim for r, l in llm.items()}
    open(os.path.join(a.calisma, "rapor.md"), "w").write(rapor(ork.durum, kullanim))
    json.dump(kullanim, open(os.path.join(a.calisma, "kullanim.json"), "w"), indent=1)
    print("rapor:", os.path.join(a.calisma, "rapor.md"))


if __name__ == "__main__":
    main()
