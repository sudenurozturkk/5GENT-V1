#!/usr/bin/env python3
"""5GENT geniş tarama: HUNİ (envanter -> triaj -> derin inceleme) + KAPSAM DEFTERİ.

Genişlik ucuz katmanda, derinlik pahalı katmanda:
  E  ENVANTER  (modelsiz, deterministik) hedef dizinlerdeki tanımları çıkarır; imza biçimi, ad ipucu
               (tip paketlerinden), static mi, kaç çağıran, ağ giriş dizinlerinden çağrılıyor mu.
  T  TRİAJ     (hızlı model, kısa bütçe) her aday işleve risk puanı; gerekçe BİREBİR alıntı ister.
               T-kapısı: doğrulanamayan alıntılı yüksek puan yarıya düşer.
  D  DERİN     (tam ajan zinciri, kapalı döngü) yalnız en riskli işlevler; K1/K2/D1/D2/Y1/Y2 kapıları.
  KAPSAM DEFTERİ her işlevin hangi aşamaya kadar incelendiğini yazar. "triajda düşük" ile
  "derin incelendi, temiz" ayrı tutulur; hiçbiri "açık yok" demek değildir.

Örnek:
  python3 fivegent/ajan/tarama.py --profil fivegent/ajan/profiller/open5gs.json --calisma /tmp/tarama1 \
      --triaj 20 --derin 3 --model-triaj qwen3.8-flash-next --butce-token 3000000
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import YedekliLLM, Butce                 # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle      # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator               # noqa: E402
from fivegent.ajan import tipler as _tipler                     # noqa: E402

_ANAHTAR = {"if", "while", "for", "switch", "return", "sizeof", "defined", "else"}
_TANIM = re.compile(r"^(?P<on>[A-Za-z_][\w \t\*]*?)?(?P<ad>[A-Za-z_]\w*)\s*\((?P<par>[^;{}]*?)\)\s*\{", re.M | re.S)
_BAYT = re.compile(r"(uint8_t|unsigned\s+char|char|void|u_char)\s*(const\s*)?\*")
_UZUN = re.compile(r"\b(size_t|ssize_t|int|uint\d+_t|unsigned|long)\s+\w*(len|size|length|n|cnt|count)\w*\b", re.I)


_GO_FUNC = re.compile(r"^func\s*(?:\(\s*\w*\s*\*?(?P<tip>\w+)(?:\[[^\]]*\])?\s*\)\s*)?(?P<ad>\w+)\s*(?:\[[^\]]*\])?\((?P<par>[^)]*)\)", re.M)


def _go_adaylar(kutu, ipuclari):
    out = []
    for hd in kutu.profil["hedef_dizinler"]:
        for dk, _, dosyalar in os.walk(os.path.join(kutu.kaynak, hd)):
            for f in sorted(dosyalar):
                if not f.endswith(".go") or f.endswith("_test.go"):
                    continue
                yol = os.path.join(dk, f); metin = open(yol, errors="replace").read()
                for m in _GO_FUNC.finditer(metin):
                    ad = ("%s.%s" % (m.group("tip"), m.group("ad"))) if m.group("tip") else m.group("ad")
                    par = m.group("par"); oz, puan = [], 0
                    if "[]byte" in par or "[]uint8" in par:
                        oz.append("tampon ([]byte)"); puan += 3
                    elif re.search(r"\bstring\b", par):
                        oz.append("dize"); puan += 1
                    if any(i in m.group("ad").lower() for i in ipuclari):
                        oz.append("ayrıştırıcı adı"); puan += 1
                    if puan <= 0:
                        continue
                    out.append({"islev": ad, "dosya": os.path.relpath(yol, kutu.kaynak), "satir": metin.count("\n", 0, m.start()) + 1,
                                "imza": re.sub(r"\s+", " ", par).strip()[:160], "statik": False, "ozellikler": oz, "envanter_puani": puan})
    return out


def envanter(kutu, tip_paketleri, en_cok=400):
    """Hedef dizinlerdeki işlev tanımları + deterministik öncelik puanı (model yok)."""
    pr = kutu.profil
    ipuclari = _tipler.ad_ipuclari(tip_paketleri)
    giris = [os.path.join(kutu.kaynak, d) for d in pr.get("giris_dizinleri", [])]
    adaylar = []
    if pr.get("dil") == "go":
        adaylar = _go_adaylar(kutu, ipuclari)
    for hd in ([] if pr.get("dil") == "go" else pr["hedef_dizinler"]):
        kok = os.path.join(kutu.kaynak, hd)
        for dk, _, dosyalar in os.walk(kok):
            if "/tests" in dk or "/test" in dk:
                continue
            for f in sorted(dosyalar):
                if not f.endswith((".c", ".cc", ".cpp")):
                    continue
                yol = os.path.join(dk, f)
                metin = open(yol, errors="replace").read()
                for m in _TANIM.finditer(metin):
                    ad, par, on = m.group("ad"), m.group("par"), (m.group("on") or "")
                    if ad in _ANAHTAR or "\n\n" in par or len(par) > 300:
                        continue
                    satir = metin.count("\n", 0, m.start("ad")) + 1
                    satir_bas = metin.rfind("\n", 0, m.start()) + 1
                    onceki = metin[max(0, satir_bas - 120):m.start("ad")]
                    statik = bool(re.search(r"\bstatic\b", on + onceki.split(";")[-1].split("}")[-1]))
                    oz, puan = [], 0
                    if _BAYT.search(par) and _UZUN.search(par):
                        oz.append("tampon+uzunluk"); puan += 3
                    elif _BAYT.search(par):
                        oz.append("tampon/dize"); puan += 1
                    if any(i in ad.lower() for i in ipuclari):
                        oz.append("ayrıştırıcı adı"); puan += 1
                    if statik:
                        oz.append("static (yalnız çağıranı üzerinden)"); puan -= 1
                    if puan <= 0:
                        continue
                    adaylar.append({"islev": ad, "dosya": os.path.relpath(yol, kutu.kaynak), "satir": satir,
                                    "imza": re.sub(r"\s+", " ", par).strip()[:160], "statik": statik,
                                    "ozellikler": oz, "envanter_puani": puan})
    adaylar.sort(key=lambda a: -a["envanter_puani"])
    adaylar = adaylar[:en_cok]
    # erişim: çağıran sayısı ve giriş dizinlerinden çağrı (en yüksek puanlılar için)
    for a in adaylar[:150]:
        desen = (r"\.%s\s*\(" % a["islev"].split(".")[1]) if "." in a["islev"] else (r"\b%s\s*\(" % a["islev"])
        rc = subprocess.run(["grep", "-rlE", "--include=*.c", "--include=*.cc", "--include=*.go", desen]
                            + kutu._okuma_kokleri(), capture_output=True, text=True).stdout.split()
        dosyalar = [x for x in rc if "/tests/" not in x]
        a["cagiran_dosya"] = max(0, len(dosyalar) - 1)
        if giris and any(x.startswith(g) for x in dosyalar for g in giris):
            a["ozellikler"].append("ağ giriş dizininden çağrılıyor"); a["envanter_puani"] += 2
        if a["cagiran_dosya"] == 0 and not a["statik"]:
            a["ozellikler"].append("çağıran yok"); a["envanter_puani"] -= 1
    adaylar.sort(key=lambda a: -a["envanter_puani"])
    return adaylar


class Tarama:
    def __init__(self, ork, llm_triaj):
        self.ork = ork
        self.kutu = ork.kutu
        self.llm_triaj = llm_triaj
        self.defter = {}

    def _defter_yaz(self):
        """Ara kayıt: arayüz süren taramayı izleyebilsin."""
        json.dump(self.defter, open(os.path.join(self.ork.calisma, "kapsam.json"), "w"), ensure_ascii=False, indent=1)

    def triaj(self, a):
        gorev = ("Hedef işlev: %s (%s:%d)\nİmza: (%s)\nEnvanter özellikleri: %s\nÇağıran dosya sayısı: %s" % (
            a["islev"], a["dosya"], a["satir"], a["imza"], ", ".join(a["ozellikler"]), a.get("cagiran_dosya")))
        eski = self.ork.llm_rol.get("triajci")
        self.ork.llm_rol["triajci"] = self.llm_triaj
        try:
            t = self.ork.rol("triajci", gorev) or {}
        finally:
            if eski is not None:
                self.ork.llm_rol["triajci"] = eski
        try:
            risk = max(0.0, min(1.0, float(t.get("risk") or 0)))
        except (TypeError, ValueError):
            risk = 0.0
        alintilar = [x for x in (t.get("alintilar") or []) if isinstance(x, dict)]
        dogru = sum(1 for x in alintilar if self.kutu.alinti_dogrula(x.get("dosya", ""), x.get("satir"), x.get("metin", ""))[0])
        not_ = ""
        if risk >= 0.5 and dogru == 0:       # T-kapısı: kanıtsız yüksek risk iddiası yarıya iner
            risk, not_ = round(risk / 2, 2), "T-kapısı: doğrulanmış alıntı yok, risk yarıya indi"
        return {"risk": risk, "ham_risk": t.get("risk"), "siniflar": t.get("siniflar"), "gerekce": (t.get("gerekce") or "")[:400],
                "dis_veri": (t.get("dis_veri") or "")[:300], "alinti": "%d/%d" % (dogru, len(alintilar)),
                "derin_inceleme": bool(t.get("derin_inceleme")), "not": not_, "sonucsuz": not t}

    def calistir(self, adaylar, triaj_sayisi, derin_sayisi, hipotez=3, kayit=None, derin_esik=0.4, derin_en_az=0):
        for a in adaylar:
            self.defter[a["islev"]] = dict(a, asama="E: envanterde (triaj yapılmadı)")
        self._defter_yaz()
        t0 = time.time()
        for a in adaylar[:triaj_sayisi]:
            if self.ork.butce and self.ork.butce.toparlanmali():
                break
            tr = self.triaj(a)
            d = self.defter[a["islev"]]
            d["triaj"] = tr
            d["asama"] = "T: triaj risk=%.2f%s" % (tr["risk"], " (sonuçsuz)" if tr["sonucsuz"] else "")
            if kayit:
                kayit("[T] %-40s risk=%.2f alıntı=%s %s" % (a["islev"], tr["risk"], tr["alinti"], tr["not"]))
            self._defter_yaz()
        sure_t = time.time() - t0
        # derin incelemeye: risk sırası (statik işlevler çağıranı üzerinden; doğrudan harness edilemez)
        sira = sorted([d for d in self.defter.values() if "triaj" in d and not d["triaj"]["sonucsuz"]],
                      key=lambda d: -(d["triaj"]["risk"] + 0.05 * d["envanter_puani"] + (0.1 if d["triaj"]["derin_inceleme"] else 0)))
        derin = [d for d in sira if d["triaj"]["risk"] >= derin_esik][:derin_sayisi]
        # Triaj yanlış negatif güvencesi: eşiğe ulaşan olmasa da en riskli `derin_en_az` işlev derine iner
        # (nghttp2, 26 Kasım: 15 triajın hepsi <0,4 -> hiç derin inceleme yapılmadı).
        for d in sira:
            if len(derin) >= max(derin_en_az, 0) or len(derin) >= max(derin_sayisi, derin_en_az):
                break
            if d not in derin:
                d["asama_notu"] = "eşik altı; derin_en_az güvencesiyle"
                derin.append(d)
        t1 = time.time()
        for d in derin:
            if self.ork.butce and self.ork.butce.toparlanmali():
                d["asama"] += " | D: atlandı (token bütçesi)"
                continue
            hedef = d["islev"]
            k = self.ork.islev_isle(hedef, hipotez)
            sonuclar = [b.get("sonuc", "?") for b in k.get("bulgular", [])]
            d["derin"] = {"sonuclar": sonuclar, "hipotez_sayisi": len(k.get("hipotezler", [])), "sure_sn": k.get("sure_sn")}
            if any(str(s).startswith("dogrulandi") for s in sonuclar):
                d["asama"] = "D: DOĞRULANDI (%s)" % ", ".join(sonuclar)
            else:
                d["asama"] = "D: derin incelendi, kanıt yok (%s) — bulamadık ≠ yok" % ", ".join(sonuclar)
            if kayit:
                kayit("[D] %-40s %s" % (hedef, d["asama"]))
            self._defter_yaz()
        return {"triaj_sn": round(sure_t), "derin_sn": round(time.time() - t1), "derin": [d["islev"] for d in derin]}


def defter_md(defter, ozet, profil):
    s = ["# 5GENT kapsam defteri — %s" % profil["ad"], "",
         "Aşamalar: E=envanter (model yok) · T=triaj (hızlı model, alıntı denetimli) · D=derin (tam ajan zinciri, kapılar).",
         "Hiçbir aşama 'açık yok' demek değildir; yalnız 'bu derinlikte bakıldı' demektir.", "",
         "Özet: " + json.dumps(ozet, ensure_ascii=False), ""]
    say = {}
    for d in defter.values():
        k = d["asama"].split(":")[0]
        say[k] = say.get(k, 0) + 1
    s.append("Aşama dağılımı: " + ", ".join("%s=%d" % kv for kv in sorted(say.items())))
    s += ["", "| İşlev | Dosya | Env. | Özellikler | Triaj risk | Alıntı | Aşama |", "|---|---|---|---|---|---|---|"]
    for d in sorted(defter.values(), key=lambda d: (-(d.get("triaj") or {}).get("risk", -1), -d["envanter_puani"])):
        tr = d.get("triaj") or {}
        s.append("| `%s` | %s:%d | %d | %s | %s | %s | %s |" % (
            d["islev"], d["dosya"], d["satir"], d["envanter_puani"], ", ".join(d["ozellikler"]),
            "%.2f" % tr["risk"] if tr else "-", tr.get("alinti", "-"), d["asama"]))
    s += ["", "## Triaj gerekçeleri (risk ≥ 0.4)", ""]
    for d in defter.values():
        tr = d.get("triaj") or {}
        if tr and tr["risk"] >= 0.4:
            s.append("- `%s` (%.2f, %s): %s %s" % (d["islev"], tr["risk"], ", ".join(tr.get("siniflar") or []),
                                                    tr["gerekce"], ("[%s]" % tr["not"]) if tr["not"] else ""))
    return "\n".join(s)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profil", required=True); p.add_argument("--calisma", required=True)
    p.add_argument("--kaynak", default=None); p.add_argument("--insa", default=None)
    p.add_argument("--triaj", type=int, default=20); p.add_argument("--derin", type=int, default=3)
    p.add_argument("--hipotez", type=int, default=3)
    p.add_argument("--derin-esik", type=float, default=0.4, help="triaj riski bu eşiği geçen işlevler derine iner")
    p.add_argument("--derin-en-az", type=int, default=1, help="eşiği geçen olmasa da en riskli N işlev derine iner")
    p.add_argument("--model", default=None); p.add_argument("--model-triaj", default=None)
    p.add_argument("--yedek-model", default=""); p.add_argument("--butce-token", type=int, default=0)
    p.add_argument("--sadece-envanter", action="store_true")
    a = p.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    profil = profil_yukle(a.profil)
    kutu = AracKutusu(a.kaynak or profil["kaynak"], a.insa or profil["insa"], a.calisma, profil=profil)
    paketler = _tipler.yukle(profil.get("tipler", []))
    t = time.time()
    adaylar = envanter(kutu, paketler)
    print("[E] %d aday işlev (%.0f sn); ilk 10: %s" % (len(adaylar), time.time() - t,
          ", ".join("%s(%d)" % (x["islev"], x["envanter_puani"]) for x in adaylar[:10])), flush=True)
    if a.sadece_envanter:
        json.dump(adaylar, open(os.path.join(a.calisma, "envanter.json"), "w"), ensure_ascii=False, indent=1)
        return
    butce = Butce(a.butce_token)
    yedek = [m for m in a.yedek_model.split(",") if m]
    ana = a.model or os.environ.get("FIVEGENT_MODEL_AD")
    llm_ana = YedekliLLM([ana] + yedek, butce=butce)
    llm_triaj = YedekliLLM([a.model_triaj or ana] + yedek, butce=butce)
    llm = {r: llm_ana for r in ("avci", "kanitci", "denetci", "yamaci", "triajci")}
    ork = Orkestrator(llm, kutu, a.calisma, butce=butce)
    ork.kaydet({"olay": "kosum_basla", "tur": "tarama", "profil": profil["ad"], "aday": len(adaylar)})
    tr = Tarama(ork, llm_triaj)
    ozet = tr.calistir(adaylar, a.triaj, a.derin, a.hipotez, kayit=lambda m: print(m, flush=True),
                       derin_esik=a.derin_esik, derin_en_az=a.derin_en_az)
    ozet.update({"aday": len(adaylar), "token": butce.harcanan, "profil": profil["ad"], "tipler": profil.get("tipler")})
    json.dump(tr.defter, open(os.path.join(a.calisma, "kapsam.json"), "w"), ensure_ascii=False, indent=1)
    kul = {}
    for l in {id(x): x for x in (llm_ana, llm_triaj)}.values():
        kul[("triaj: " if l is llm_triaj and l is not llm_ana else "") + l.model] = l.kullanim
    json.dump(kul, open(os.path.join(a.calisma, "kullanim.json"), "w"), indent=1)
    open(os.path.join(a.calisma, "kapsam.md"), "w").write(defter_md(tr.defter, ozet, profil))
    print("kapsam defteri:", os.path.join(a.calisma, "kapsam.md"))


if __name__ == "__main__":
    main()
