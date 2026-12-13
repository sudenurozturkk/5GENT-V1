#!/usr/bin/env python3
"""5GENT — projeler arası varyant analizi (bilinen hata deseni -> başka kod tabanında aday yerler).

varyant.py aynı projenin geçmiş yamalarından desen çıkarır. Bu modül, bir projede BULUNMUŞ bir hatanın desenini
(desen kartı) başka bir projede arar. Model girdi ya da bulgu üretmez; yalnız ARAMA PLANI (ripgrep düzenli ifadeleri)
yazar ve isteğe bağlı olarak adayları ayıklar. Aramayı ve alıntı doğrulamasını kod yapar.

  P  PLAN    kart -> [{regex, neden}]  (modelli: LLM yazar; modelsiz: kartın kural_aramalari)
  A  ARAMA   rg ile hedef kökte, test dosyaları hariç; sorgu başına üst sınır
  E  ELEME   (modelli) her aday için {karar: aday|ilgisiz, gerekce, alinti}; alıntı dosyada birebir yoksa karar düşer
  K  KAYIT   docs/veri/kosular.jsonl şemasında bir satır (model, süre, token, aday, doğrulanan=None)

Doğrulama (K1) bu modülün işi değildir: adaylar hipotezdir, lab ya da birim testiyle ayrıca doğrulanır.

Örnek:
  python3 fivegent/ajan/capraz_varyant.py --kartlar fivegent/ajan/desenler/open5gs-5306-5312.json \\
      --hedef /tmp/hedefler/free5gc-smf --hedef /tmp/hedefler/free5gc-upf --dil go --cikti /tmp/cv1
"""
import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

DIL_GLOB = {"go": ["*.go", "!*_test.go", "!**/mock*/**", "!**/testtools/**"], "c": ["*.c", "*.h"], "cpp": ["*.cpp", "*.hpp", "*.cc", "*.h"]}
SORGU_SINIRI = 40
BAGLAM = 2

PLAN_ISTEMI = """Bir C projesinde bulunmuş bir hatanın desenini başka bir projede ({dil}) arıyoruz.
Desen: {aciklama}
Kök neden: {kok_neden}
Görevin yalnız bir ARAMA PLANI yazmak: ripgrep (Rust regex sözdizimi, tek satır) düzenli ifadeleri. Hedef dilde aynı
kök nedeni gösterebilecek kalıpları hedefle. En çok 6 ifade. Bulgu, açıklama ya da girdi yazma.
Yalnız JSON döndür: {{"aramalar": [{{"regex": "...", "neden": "kısa"}}]}}"""

ELEME_ISTEMI = """Desen: {aciklama}
Kök neden: {kok_neden}
Aday konum: {dosya}:{satir}
```
{baglam}
```
Bu konum aynı kök nedeni taşıyor mu? Ağdan gelen bir girdinin buraya ulaşıp ulaşmadığını bilmiyorsan "belirsiz" de.
Yalnız JSON: {{"karar": "aday|ilgisiz|belirsiz", "gerekce": "en çok 2 cümle", "alinti": "yukarıdaki koddan birebir tek satır"}}"""


def _json_ayikla(metin):
    m = re.search(r"\{.*\}", metin or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def plan_uret(kart, dil, llm=None):
    """(aramalar, kaynak) döndürür. Modelin yazdığı ifadeler derlenemiyorsa atılır."""
    if llm is None:
        return [dict(a) for a in kart.get("kural_aramalari", {}).get(dil, [])], "kural"
    yanit = llm(PLAN_ISTEMI.format(dil=dil, aciklama=kart["aciklama"], kok_neden=kart["kok_neden"]))
    d = _json_ayikla(yanit) or {}
    gecerli = []
    for a in (d.get("aramalar") or [])[:6]:
        try:
            re.compile(a.get("regex", ""))
        except re.error:
            continue
        if a.get("regex"):
            gecerli.append({"regex": a["regex"], "neden": str(a.get("neden", ""))[:200]})
    return gecerli, "model"


def _dosya_uygun(yol, dil):
    ad = os.path.basename(yol)
    dahil = [g for g in DIL_GLOB[dil] if not g.startswith("!")]
    haric = [g[1:] for g in DIL_GLOB[dil] if g.startswith("!")]
    return any(fnmatch.fnmatch(ad, g) for g in dahil) and not any(
        fnmatch.fnmatch(ad, g) or fnmatch.fnmatch(yol, g.replace("**/", "*/")) for g in haric)


def _python_ara(regex, kok, dil):
    """rg yoksa (ör. CI) aynı sonucu veren yavaş yol."""
    r, cikti = re.compile(regex), []
    for dizin, _, dosyalar in sorted(os.walk(kok)):
        for ad in sorted(dosyalar):
            yol = os.path.join(dizin, ad)
            if not _dosya_uygun(yol, dil):
                continue
            try:
                for i, satir in enumerate(open(yol, errors="replace"), 1):
                    if r.search(satir):
                        cikti.append("%s:%d:%s" % (yol, i, satir.rstrip("\n")))
            except OSError:
                continue
    return cikti


def ara(aramalar, kokler, dil):
    adaylar, gorulen = [], set()
    glob = sum((["-g", g] for g in DIL_GLOB[dil]), [])
    rg = shutil.which("rg")
    for a in aramalar:
        for kok in kokler:
            if rg:
                satirlar = subprocess.run([rg, "-n", "--no-heading", "-e", a["regex"], *glob, kok],
                                          capture_output=True, text=True, timeout=60).stdout.splitlines()
            else:
                satirlar = _python_ara(a["regex"], kok, dil)
            for satir in satirlar[:SORGU_SINIRI]:
                m = re.match(r"(.+?):(\d+):(.*)", satir)
                if not m or (m.group(1), m.group(2)) in gorulen:
                    continue
                gorulen.add((m.group(1), m.group(2)))
                adaylar.append({"dosya": m.group(1), "satir": int(m.group(2)), "metin": m.group(3).strip()[:300],
                                "regex": a["regex"]})
    return adaylar


def baglam(dosya, satir, n=BAGLAM):
    try:
        satirlar = open(dosya, errors="replace").read().splitlines()
    except OSError:
        return ""
    bas, son = max(0, satir - 1 - n), min(len(satirlar), satir + n)
    return "\n".join(satirlar[bas:son])


def ele(kart, adaylar, llm, en_cok=None):
    """en_cok: modele sorulacak aday sayısı üst sınırı (kalanlar karar='sorulmadi' kalır; maliyeti sınırlar)."""
    for i, a in enumerate(adaylar):
        if en_cok is not None and i >= en_cok:
            a.update(karar="sorulmadi", gerekce="")
            continue
        b = baglam(a["dosya"], a["satir"], 6)
        d = _json_ayikla(llm(ELEME_ISTEMI.format(aciklama=kart["aciklama"], kok_neden=kart["kok_neden"],
                                                  dosya=a["dosya"], satir=a["satir"], baglam=b))) or {}
        karar = d.get("karar") if d.get("karar") in ("aday", "ilgisiz", "belirsiz") else "belirsiz"
        alinti = str(d.get("alinti", "")).strip()
        if karar == "aday" and (not alinti or alinti not in b):      # alıntı kapısı: uydurma satır kabul edilmez
            karar = "belirsiz"
        a.update(karar=karar, gerekce=str(d.get("gerekce", ""))[:300])
    return adaylar


def llm_olustur(model=None):
    """FIVEGENT_MODEL_UC/AD/ANAHTAR ortamı yoksa (None, None): modelsiz koşu."""
    if not (os.environ.get("FIVEGENT_MODEL_UC") and (model or os.environ.get("FIVEGENT_MODEL_AD"))):
        return None, None
    from fivegent.ajan.llm import LLM
    istemci = LLM(model=model, max_tokens=1200)

    def cagir(istem):
        return istemci.sohbet([{"role": "user", "content": istem}]).get("content") or ""
    return cagir, istemci


def kos(kartlar, kokler, dil, cikti, model_kullan=True, model=None, eleme_siniri=None):
    os.makedirs(cikti, exist_ok=True)
    llm, istemci = llm_olustur(model) if model_kullan else (None, None)
    t0 = time.time()
    sonuc = []
    for kart in kartlar:
        aramalar, kaynak = plan_uret(kart, dil, llm)
        adaylar = ara(aramalar, kokler, dil)
        if llm:
            adaylar = ele(kart, adaylar, llm, eleme_siniri)
        sonuc.append({"kart": kart["id"], "plan_kaynagi": kaynak, "aramalar": aramalar, "adaylar": adaylar})
        json.dump(sonuc, open(os.path.join(cikti, "adaylar_kismi.json"), "w"), ensure_ascii=False)    # kesilen koşuda kaybolmasın
        print(kart["id"], kaynak, "aday=%d" % len(adaylar), flush=True)
    sure = round(time.time() - t0, 1)
    json.dump(sonuc, open(os.path.join(cikti, "adaylar.json"), "w"), ensure_ascii=False, indent=1)
    k = istemci.kullanim if istemci else {}
    kayit = {"kosu_id": "capraz-varyant-%d" % int(t0), "tarih_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)),
             "hedef": {"proje": ",".join(os.path.basename(k.rstrip("/")) for k in kokler), "dil": dil},
             "yontem": "capraz-varyant", "model": istemci.model if istemci else None, "cagri": k.get("istek", 0),
             "girdi_token": k.get("girdi"), "cikti_token": k.get("cikti"), "kredi_cr": None,
             "duvar_suresi_sn": sure, "vaka": len(kartlar), "aday": sum(len(s["adaylar"]) for s in sonuc),
             "aday_model_onayli": sum(1 for s in sonuc for a in s["adaylar"] if a.get("karar") == "aday"),
             "eleme_siniri": eleme_siniri,
             "dogrulanan_k1": None, "bulgular": [], "sonuc": "aday-uretildi", "not": ""}
    open(os.path.join(cikti, "kosu.json"), "w").write(json.dumps(kayit, ensure_ascii=False))
    return sonuc, kayit


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--kartlar", required=True)
    ap.add_argument("--hedef", action="append", required=True)
    ap.add_argument("--dil", default="go", choices=sorted(DIL_GLOB))
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--modelsiz", action="store_true")
    ap.add_argument("--eleme-siniri", type=int, help="kart başına modele sorulacak en çok aday (maliyet sınırı)")
    ap.add_argument("--model", help="FIVEGENT_MODEL_AD yerine (iki modeli kıyaslamak için)")
    a = ap.parse_args()
    kartlar = json.load(open(a.kartlar))["kartlar"]
    sonuc, kayit = kos(kartlar, a.hedef, a.dil, a.cikti, model_kullan=not a.modelsiz, model=a.model, eleme_siniri=a.eleme_siniri)
    for s in sonuc:
        print("%-6s %-6s aday=%d" % (s["kart"], s["plan_kaynagi"], len(s["adaylar"])))
    print(json.dumps(kayit, ensure_ascii=False))


if __name__ == "__main__":
    main()
