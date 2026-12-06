#!/usr/bin/env python3
"""Ajan desen yazarı: model hedef sürümün kaynak kodunu (UPF'in PFCP / IPFW ayrıştırma yolları) işlev hizalı parçalar hâlinde
okur ve her parça için BİLDİRİMSEL mutasyon önerileri döndürür (JSON). Model kod yazmaz; önerileri hiçbir yerde çalıştırılmaz.
Öneriler 5GENT'in kendi kodlayıcısıyla (pfcp.adim_kodla) şemaya göre doğrulanır, kodlanamayanlar atılır, kalanlar katalog
biçiminde (sınıf "ajan") yazılır; çökme kararını yine canlı lab, kapılar ve farklılık ölçütü verir.

Neden: 29 Kasım ölçümü — durum ekseni P17'yi kapatmadı, eksik olan değer anlam bilgisiydi (hangi metin/değer ayrıştırıcıyı
bozar). Bu, kaynak okuyup "bu girdi şu dalı kırar" demek; dil modelinin güçlü olduğu iş. Deney: dondurulmuş katalog ile
katalog + ajan desenleri aynı kör kümede (kume_kor_v1) karşılaştırılır.

Kâhin dürüstlüğü: model düzeltme commit'lerini GÖRMEZ; yalnız düzeltme ÖNCESİ sürümün sabit dosya kümesini okur (dosya kümesi
düzeltmenin dokunduğu dosyalara göre seçilmez). Ezber riski (modelin Open5GS geçmişini bilmesi) ayrıca kayda geçer.

Güvenlik: anahtar yalnız ortamdan; model çıktısı yalnız json.loads ile veri olarak okunur; işlem adları beyaz listede, hex
uzunluğu ve tekrar sayısı sınırlı; yalnız yerel kayıt dosyası yazılır.

Kullanım: python3 desen_yazari.py --kaynak <kaynak> --cikti /tmp/ajan_desen/<sürüm>.json [--model glm-5.3] [--en-cok-parca 40]
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import desenler, pfcp     # noqa: E402

SURUM = "desen-yazari-v2"
DOSYALAR = ("lib/pfcp/handler.c", "lib/pfcp/types.c", "lib/ipfw/ogs-ipfw.c", "src/upf/n4-handler.c", "src/upf/context.c",
            "lib/pfcp/context.c", "lib/pfcp/util.c", "lib/pfcp/rule-match.c")
MESAJLAR = ("assoc_setup", "sess_est", "sess_mod")
ISLEMLER = ("ie_deger", "ie_ekle", "ie_sil", "uzunluk_boz", "cogalt")
PARAMETRELER = ("qer_sayisi", "urr_sayisi", "kural_sayisi", "sdf", "ohc_ip", "pdn_type", "network_instance", "ue_ip")
EN_COK_HEX = 4096
PARCA_SATIR = 320

SISTEM = """You are a defensive pre-release security auditor for an open-source 5G core (Open5GS UPF, PFCP N4 interface).
Your job: read the C source excerpt and propose PFCP inputs that would make THIS code misbehave (assertion/abort, NULL
dereference, out-of-bounds read/write, undefined behaviour such as bad shifts or signed overflow, use-after-free), so
the developers can fix it before release. Inputs are sent only to a local test instance in a sandbox.
Focus on VALUE semantics: which concrete field values, lengths, flag combinations, text grammar edge cases (e.g. flow
descriptions), counts, or reference IDs reach an unchecked branch. Prefer inputs a peer could legitimately send.
Answer ONLY with JSON, no prose, in this schema:
{"desenler": [{"mesaj": "assoc_setup|sess_est|sess_mod",
               "parametre": {optional template parameters},
               "mutasyon": [{"islem": "ie_deger|ie_ekle|ie_sil|uzunluk_boz|cogalt", "yol": [IE names from the template],
                             "hex": "IE value bytes as hex (ie_deger/ie_ekle)", "tip": "IE name (ie_ekle only)",
                             "uzunluk": int (uzunluk_boz only), "tekrar": int (cogalt / ie_ekle repeat, <=300)}],
               "hedef": "function name in the excerpt", "gerekce": "one sentence: which check is missing"}]}
For SDF flow-description TEXT use "parametre": {"sdf": "..."} only (5GENT encodes the SDF Filter IE); do not hand-encode
sdf_filter hex. Use "hex" only for binary IEs, with an even number of hex digits.
At most 12 entries. Every entry must target code in THIS excerpt. If nothing in the excerpt parses peer input, return
{"desenler": []}."""


def parcalar(kaynak, dosyalar=DOSYALAR, satir=PARCA_SATIR):
    """İşlev hizalı parçalar: sütun 0'da başlayan '{' satırından önceki imza işlev başı sayılır."""
    out = []
    for f in dosyalar:
        yol = os.path.join(kaynak, f)
        if not os.path.exists(yol):
            continue
        sat = open(yol, errors="replace").read().split("\n")
        baslar = []
        for i in range(1, len(sat)):
            if sat[i].rstrip() == "{":                      # sütun 0'da '{': işlev gövdesi; imzanın ilk satırına geri yürü
                j = i - 1
                while j > 0 and sat[j][:1] in (" ", "\t"):
                    j -= 1
                baslar.append(j)
        baslar = sorted({0} | set(baslar)) + [len(sat)]
        bas = 0
        for b in baslar[1:]:
            if b - bas >= satir or b == len(sat):
                if b > bas:
                    out.append({"dosya": f, "bas": bas + 1, "son": b, "metin": "\n".join(sat[bas:b])})
                bas = b
    return out


def sablon_ozeti():
    """Modelin yol ve değer seçebilmesi için şablonların IE yolları ve mevcut değerleri."""
    sat = []
    for m in MESAJLAR:
        tip, ies = pfcp.sablon(m, dict(desenler.TEMEL, cp_seid=7))
        sat.append("## %s (PFCP message type %d)" % (m, tip))

        def gez(liste, onek):
            for x in liste:
                ad = pfcp.ad_bul(x["tip"])
                y = onek + [ad]
                if x.get("alt") is None:
                    sat.append("  %s = %s" % ("/".join(y), (x.get("deger") or b"").hex()[:80]))
                else:
                    sat.append("  %s/ (grouped)" % "/".join(y))
                    gez(x["alt"], y)
        gez(ies, [])
    sat.append("Template parameters (optional, 'parametre'): qer_sayisi, urr_sayisi, kural_sayisi (int counts), sdf (SDF "
               "flow description text, adds an SDF Filter to the PDI), ohc_ip (Outer Header Creation peer IP), pdn_type "
               "(int), network_instance (text), ue_ip (IPv4 text).")
    sat.append("Lifecycle sent: assoc_setup -> sess_est -> sess_mod -> sess_del; your mutation applies to the chosen message.")
    return "\n".join(sat)


def _json_cikar(metin):
    """İlk geçerli JSON nesnesini okur (29 Kasım: model sonuna fazladan ']}' ekledi; raw_decode kalanı yok sayar)."""
    metin = (metin or "").strip()
    i = metin.find("{")
    while i >= 0:
        try:
            return json.JSONDecoder().raw_decode(metin[i:])[0]
        except ValueError:
            i = metin.find("{", i + 1)
    return None


def dogrula(oneri):
    """Bir öneriyi şemaya göre süzer ve kodlar. Döndürür (dizi, None) ya da (None, neden). Hiçbir alan çalıştırılmaz."""
    if not isinstance(oneri, dict):
        return None, "nesne değil"
    mesaj = oneri.get("mesaj")
    if mesaj not in MESAJLAR:
        return None, "mesaj"
    param = oneri.get("parametre") or {}
    if not isinstance(param, dict) or any(k not in PARAMETRELER for k in param):
        return None, "parametre"
    for k in ("qer_sayisi", "urr_sayisi", "kural_sayisi", "pdn_type"):
        if k in param and (not isinstance(param[k], int) or not 0 <= param[k] <= 64):
            return None, "parametre aralığı"
    for k in ("sdf", "ohc_ip", "network_instance", "ue_ip"):
        if k in param and (not isinstance(param[k], str) or len(param[k]) > 2000):
            return None, "parametre metni"
    mut = []
    for x in oneri.get("mutasyon") or []:
        if not isinstance(x, dict) or x.get("islem") not in ISLEMLER:
            return None, "işlem"
        yol = x.get("yol") or []
        if not isinstance(yol, list) or not all(isinstance(t, str) and re.fullmatch(r"[a-z0-9_]{1,60}", t) for t in yol) or len(yol) > 6:
            return None, "yol"
        y = {"islem": x["islem"], "yol": yol}
        if x["islem"] in ("ie_deger", "ie_ekle"):
            h = str(x.get("hex") or "")
            if len(h) > EN_COK_HEX or not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", h):
                return None, "hex"
            y["hex"] = h.lower()
        if x["islem"] == "ie_ekle":
            if not isinstance(x.get("tip"), str) or not re.fullmatch(r"[a-z0-9_]{1,60}", x["tip"]):
                return None, "tip"
            y["tip"] = x["tip"]
        if x["islem"] == "uzunluk_boz":
            if not isinstance(x.get("uzunluk"), int) or not 0 <= x["uzunluk"] <= 65535:
                return None, "uzunluk"
            y["uzunluk"] = x["uzunluk"]
        if "tekrar" in x and x["islem"] in ("cogalt", "ie_ekle"):
            if not isinstance(x["tekrar"], int) or not 1 <= x["tekrar"] <= 300:
                return None, "tekrar"
            y["tekrar"] = x["tekrar"]
        mut.append(y)
    if not mut and not param:
        return None, "boş"
    dizi = desenler._mutasyonlu(mesaj, mut, param)
    try:
        for a in dizi:
            pfcp.adim_kodla(a, 1, {"up_seid": 1})
    except Exception as e:                   # kodlanamayan yol / tür: öneri atılır
        return None, "kodlanamadı: %s" % str(e)[:80]
    return dizi, None


def yaz(kaynak, cikti, llm, onbellek_dizini, en_cok_parca=0, gunluk=print, paralel=4, tekrar=1):
    os.makedirs(onbellek_dizini, exist_ok=True)
    # önbellek anahtarı istenen birincil modelle sabit (YedekliLLM düşen modeli sona alınca llm.model değişiyor; 29 Kasım)
    etiket = llm.model + ("" if tekrar == 1 else "-r%d" % tekrar)     # tekrar > 1: model her parçayı yeniden yanıtlar (k tekrar)
    yanitlayan = {}
    ozet = sablon_ozeti()
    pr = parcalar(kaynak)
    if en_cok_parca:
        pr = pr[:en_cok_parca]
    sonuc, red, sayac = [], {}, {"parca": len(pr), "onbellek": 0, "cagri": 0, "oneri": 0, "gecerli": 0}
    t = time.time()
    def bir_parca(p):
        anahtar = hashlib.sha256((SURUM + etiket + p["metin"]).encode()).hexdigest()[:24]
        ob = os.path.join(onbellek_dizini, anahtar + ".json")
        if os.path.exists(ob):
            return p, json.load(open(ob)), True
        msj = [{"role": "system", "content": SISTEM},
               {"role": "user", "content": "PFCP templates (paths and current values):\n%s\n\nSource excerpt %s lines %d-%d:\n```c\n%s\n```"
                % (ozet, p["dosya"], p["bas"], p["son"], p["metin"])}]
        try:
            y = llm.sohbet(msj)
        except Exception as e:
            gunluk("  [!] %s:%d model hatası: %s" % (p["dosya"], p["bas"], str(e)[:100]))
            return p, None, False
        yanit = {"metin": y.get("content") or "", "model": getattr(llm, "son_model", llm.model)}
        json.dump(yanit, open(ob, "w"), ensure_ascii=False)
        return p, yanit, False

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=paralel) as ex:
        for p, yanit, onb in ex.map(bir_parca, pr):
            if yanit is None:
                sayac["hata"] = sayac.get("hata", 0) + 1
                continue
            sayac["onbellek" if onb else "cagri"] += 1
            yanitlayan[yanit.get("model", "?")] = yanitlayan.get(yanit.get("model", "?"), 0) + 1
            j = _json_cikar(yanit["metin"]) or {}
            oneriler = j.get("desenler") if isinstance(j, dict) and isinstance(j.get("desenler"), list) else []
            for i, o in enumerate(oneriler[:12]):
                sayac["oneri"] += 1
                dizi, neden = dogrula(o)
                if dizi is None:
                    red[neden.split(":")[0]] = red.get(neden.split(":")[0], 0) + 1
                    continue
                sayac["gecerli"] += 1
                ad = "%s:%s@%s:%d#%d" % (o["mesaj"], str(o.get("hedef") or "?")[:40], os.path.basename(p["dosya"]), p["bas"], i)
                sonuc.append({"sinif": "ajan", "ad": ad, "dizi": dizi, "gerekce": str(o.get("gerekce") or "")[:300],
                              "hedef": str(o.get("hedef") or "")[:80], "parca": "%s:%d-%d" % (p["dosya"], p["bas"], p["son"])})
            gunluk("  %s:%d-%d -> %d öneri (toplam geçerli %d)%s" % (p["dosya"], p["bas"], p["son"], len(oneriler), sayac["gecerli"],
                                                                    " [önbellek]" if onb else ""))
    # aynı baytları üreten öneriler tekilleştirilir
    tekil, goruldu = [], set()
    for s in sonuc:
        k = json.dumps(s["dizi"], sort_keys=True)
        if k not in goruldu:
            goruldu.add(k)
            tekil.append(s)
    sayac.update(tekil=len(tekil), red=red, sure_sn=round(time.time() - t), model=etiket, yanitlayan_model=yanitlayan, surum=SURUM,
                 kullanim={k: v for k, v in llm.kullanim.items() if isinstance(v, (int, float))})
    json.dump({"ozet": sayac, "desenler": tekil}, open(cikti, "w"), ensure_ascii=False, indent=1)
    return sayac


TUR2 = """Below are the inputs you proposed earlier for this excerpt and what the live UPF answered at each lifecycle step
(assoc_setup, sess_est, sess_mod, sess_del; PFCP Cause names; null = no answer). None of them crashed.
"Request accepted" everywhere usually means the input never reached an error path; an early rejection (e.g. "Mandatory IE
incorrect", "Mandatory IE missing") means validation stopped it BEFORE the unchecked code you were aiming at.
Using the source excerpt again, propose up to 8 NEW inputs that pass the early validation and reach deeper unchecked code
(different values, combinations, counts, or the other message). Same JSON schema as before. Do not repeat earlier inputs."""


def _ozet_oneri(d):
    a = next((x for x in d["dizi"] if x.get("mutasyon") or x.get("parametre", {}).keys() - {"cp_seid", "qer_sayisi", "urr_sayisi"}), d["dizi"][1])
    return {"mesaj": a.get("sablon"), "parametre": {k: v for k, v in (a.get("parametre") or {}).items() if k not in ("cp_seid",)},
            "mutasyon": a.get("mutasyon") or [], "gerekce": d.get("gerekce", "")[:160]}


def geri_bildirim(onceki, kayit):
    """Tur 1 önerilerini canlı yanıtlarla eşler. ÇÖKEN desenler modele GÖNDERİLMEZ (bildirilmemiş bulgu ayrıntısı kuralı);
    yalnız çökmeyenlerin Cause dizisi gider. Döndürür: {parca: [(öneri özeti, yanıtlar)]}."""
    yan = {}
    for satir in open(kayit):
        o = json.loads(satir)
        yan[o["ad"].split("|", 1)[-1]] = o
    out = {}
    for d in json.load(open(onceki))["desenler"]:
        o = yan.get(d["ad"])
        if not o or o.get("durum") != "temiz":
            continue
        out.setdefault(d["parca"], []).append((_ozet_oneri(d), o.get("yanitlar")))
    return out


def yaz_tur2(kaynak, onceki, kayit, cikti, llm, onbellek_dizini, gunluk=print, paralel=4):
    os.makedirs(onbellek_dizini, exist_ok=True)
    gb = geri_bildirim(onceki, kayit)
    pr = {"%s:%d-%d" % (p["dosya"], p["bas"], p["son"]): p for p in parcalar(kaynak)}
    ozet, etiket, sonuc, red = sablon_ozeti(), llm.model, [], {}
    sayac = {"parca": 0, "onbellek": 0, "cagri": 0, "oneri": 0, "gecerli": 0}
    eski = {json.dumps(d["dizi"], sort_keys=True) for d in json.load(open(onceki))["desenler"]}
    t = time.time()

    def bir(anahtar_parca):
        p, ornek = pr[anahtar_parca], gb[anahtar_parca]
        metin = json.dumps([{"oneri": o, "yanitlar": y} for o, y in ornek], ensure_ascii=False)[:12000]
        k = hashlib.sha256((SURUM + "-tur2" + etiket + p["metin"] + metin).encode()).hexdigest()[:24]
        ob = os.path.join(onbellek_dizini, k + ".json")
        if os.path.exists(ob):
            return p, json.load(open(ob)), True
        msj = [{"role": "system", "content": SISTEM},
               {"role": "user", "content": "PFCP templates (paths and current values):\n%s\n\nSource excerpt %s lines %d-%d:\n```c\n%s\n```\n\n%s\n%s"
                % (ozet, p["dosya"], p["bas"], p["son"], p["metin"], TUR2, metin)}]
        try:
            y = llm.sohbet(msj)
        except Exception as e:
            gunluk("  [!] %s model hatası: %s" % (anahtar_parca, str(e)[:100]))
            return p, None, False
        yanit = {"metin": y.get("content") or "", "model": getattr(llm, "son_model", llm.model)}
        json.dump(yanit, open(ob, "w"), ensure_ascii=False)
        return p, yanit, False

    from concurrent.futures import ThreadPoolExecutor
    hedefler = [k for k in gb if k in pr]
    sayac["parca"] = len(hedefler)
    with ThreadPoolExecutor(max_workers=paralel) as ex:
        for p, yanit, onb in ex.map(bir, hedefler):
            if yanit is None:
                continue
            sayac["onbellek" if onb else "cagri"] += 1
            j = _json_cikar(yanit["metin"]) or {}
            for i, o in enumerate((j.get("desenler") if isinstance(j, dict) and isinstance(j.get("desenler"), list) else [])[:8]):
                sayac["oneri"] += 1
                dizi, neden = dogrula(o)
                if dizi is None:
                    red[neden.split(":")[0]] = red.get(neden.split(":")[0], 0) + 1
                    continue
                if json.dumps(dizi, sort_keys=True) in eski:
                    red["tekrar"] = red.get("tekrar", 0) + 1
                    continue
                sayac["gecerli"] += 1
                sonuc.append({"sinif": "ajan-t2", "ad": "t2:%s:%s@%s:%d#%d" % (o["mesaj"], str(o.get("hedef") or "?")[:40],
                              os.path.basename(p["dosya"]), p["bas"], i), "dizi": dizi, "gerekce": str(o.get("gerekce") or "")[:300],
                              "hedef": str(o.get("hedef") or "")[:80], "parca": "%s:%d-%d" % (p["dosya"], p["bas"], p["son"])})
    tekil, gor = [], set()
    for x in sonuc:
        k = json.dumps(x["dizi"], sort_keys=True)
        if k not in gor:
            gor.add(k); tekil.append(x)
    sayac.update(tekil=len(tekil), red=red, sure_sn=round(time.time() - t), model=etiket, surum=SURUM + "-tur2")
    json.dump({"ozet": sayac, "desenler": tekil}, open(cikti, "w"), ensure_ascii=False, indent=1)
    return sayac


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaynak", required=True); ap.add_argument("--cikti", required=True)
    ap.add_argument("--model", default=os.environ.get("FIVEGENT_MODEL_AD"))
    ap.add_argument("--yedek", default="qwen3.8-flash-next,deepseek-v4.1-flash")
    ap.add_argument("--onbellek", default=os.path.expanduser("~/.5gent/desen_yazari_onbellek"))
    ap.add_argument("--en-cok-parca", type=int, default=0); ap.add_argument("--paralel", type=int, default=4)
    ap.add_argument("--tekrar", type=int, default=1, help="tekrar numarası (önbellek anahtarına girer; k tekrarlı ölçüm)")
    ap.add_argument("--tur2-onceki", default=None, help="tur 1 desen dosyası; --tur2-kayit ile geri bildirimli ikinci tur")
    ap.add_argument("--tur2-kayit", default=None, help="tur 1 desenlerinin canlı tarama kaydı (durumlu_tarama kayit.jsonl)")
    a = ap.parse_args()
    from fivegent.ajan.llm import YedekliLLM
    llm = YedekliLLM([a.model] + [y for y in a.yedek.split(",") if y and y != a.model], max_tokens=6000)
    if a.tur2_onceki:
        print(json.dumps(yaz_tur2(a.kaynak, a.tur2_onceki, a.tur2_kayit, a.cikti, llm, a.onbellek, paralel=a.paralel), ensure_ascii=False), flush=True)
    else:
        print(json.dumps(yaz(a.kaynak, a.cikti, llm, a.onbellek, a.en_cok_parca, paralel=a.paralel, tekrar=a.tekrar), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
