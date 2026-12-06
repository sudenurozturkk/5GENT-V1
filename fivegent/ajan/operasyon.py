#!/usr/bin/env python3
"""5GENT kırmızı takım operasyonu (ortak panolu çok-bakışlı ajan ekibi).
Örnek:
  python3 fivegent/ajan/operasyon.py --kaynak /tmp/open5gs --insa /tmp/open5gs/build_fuzz --calisma /tmp/op1 \
     --kapsam "lib/proto/types.c yardımcı ayrıştırıcıları ve onları çağıran NAS/GTP/SGsAP giriş noktaları" \
     --model-uzman-tamsayi qwen3.8-flash-next
Çıktılar: operasyon_raporu.md, pano.jsonl (haberleşme dökümü), kayit.jsonl, operasyon.json."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import LLM, YedekliLLM, Butce                          # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle               # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator          # noqa: E402
from fivegent.ajan.ekip import Operasyon, operasyon_raporu  # noqa: E402
from fivegent.ajan.ekip_roller import BAKIS                # noqa: E402
from fivegent.ajan.roller import ROLLER                    # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profil", default=None, help="hedef profili (profiller/*.json); yoksa Open5GS")
    p.add_argument("--kaynak", default=None); p.add_argument("--insa", default=None)
    p.add_argument("--butce-token", type=int, default=0, help="koşum geneli token sınırı (0: sınırsız)")
    p.add_argument("--yedek-model", default="", help="virgüllü yedek modeller (birincil düşerse)")
    p.add_argument("--calisma", required=True); p.add_argument("--kapsam", required=True)
    p.add_argument("--devam", action="store_true", help="--calisma'daki panodan kaldığı yerden devam et")
    p.add_argument("--senaryo", type=int, default=3); p.add_argument("--kanit", type=int, default=3)
    gruplar = ["lider", "kanitci", "denetci", "yamaci"] + ["uzman-" + b for b in BAKIS]
    for g in gruplar:
        p.add_argument("--model-" + g, default=None)
    a = p.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    profil = profil_yukle(a.profil) if a.profil else None
    kaynak = a.kaynak or (profil or {}).get("kaynak"); insa = a.insa or (profil or {}).get("insa")
    if not kaynak or not insa:
        p.error("--kaynak/--insa ya da bunları içeren --profil gerekli")
    butce = Butce(a.butce_token)
    yedekler = [m for m in a.yedek_model.split(",") if m]
    onbellek = {}

    def llm_for(model):
        model = model or os.environ.get("FIVEGENT_MODEL_AD")
        if model not in onbellek:
            onbellek[model] = YedekliLLM([model] + [y for y in yedekler if y != model], butce=butce)
        return onbellek[model]

    llm = {}
    for rol in ROLLER:
        grup = "lider" if rol.startswith("lider") else ("uzman-" + rol.split("_")[1] if rol.startswith("uzman_") else rol)
        llm[rol] = llm_for(getattr(a, "model_" + grup.replace("-", "_"), None))
    kutu = AracKutusu(kaynak, insa, a.calisma, profil=profil)
    ork = Orkestrator(llm, kutu, a.calisma, butce=butce)
    op = Operasyon(ork, a.senaryo, a.kanit)
    ork.kaydet({"olay": "kosum_basla", "tur": "operasyon", "profil": (profil or {}).get("ad", "open5gs")})
    op.calistir(a.kapsam, devam=a.devam)
    kullanim = {m: l.kullanim for m, l in onbellek.items()}
    open(os.path.join(a.calisma, "operasyon_raporu.md"), "w").write(operasyon_raporu(op, kullanim))
    json.dump(kullanim, open(os.path.join(a.calisma, "kullanim.json"), "w"), indent=1)
    for b in op.sonuc["bulgular"]:
        print("[%s] %s -> %s" % (b.get("pano_id"), b.get("islev"), b.get("sonuc")))
    print("rapor:", os.path.join(a.calisma, "operasyon_raporu.md"))


if __name__ == "__main__":
    main()
