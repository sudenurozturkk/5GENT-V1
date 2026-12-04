#!/usr/bin/env python3
"""5GENT varyant tarayıcı: 'serbest bırak, sonra kullan' deseni.

Bulunan gerçek UAF (ogs_sock_socket): ogs_sock_destroy(sock); ... sock->family
Bu betik aynı deseni kod tabanında arar (v2, 25 Kasım: else-dalı ve yorum
satırı yanlış alarmları elendi): bir serbest bırakma çağrısından sonra,
aynı fonksiyon bloğu içinde, araya yeniden atama girmeden aynı değişkene
erişim (var->, *var, var[..]). Statik, sezgisel; her aday elle doğrulanmalı.
"""
import re, sys, os, json

KOK = sys.argv[1] if len(sys.argv) > 1 else "."
PENCERE = int(sys.argv[2]) if len(sys.argv) > 2 else 8

# free/destroy/remove/final benzeri serbest bırakıcılar
SERBEST = re.compile(
    r'\b(ogs_free|free|ogs_pkbuf_free|talloc_free|'
    r'[a-z0-9_]+_(?:destroy|free|remove|delete|release))\s*\(\s*'
    # v4: hedef bir alan ifadesi de olabilir (ör. sess->serving_nf_id)
    r'([A-Za-z_][A-Za-z0-9_]*(?:(?:->|\.)[A-Za-z_][A-Za-z0-9_]*)*)\s*\)\s*;')
# v4: iki argümanlı havuz iadesi: ogs_pool_free(&havuz, x) / ogs_pool_id_free(&havuz, x)
HAVUZ = re.compile(
    r'\b(ogs_pool_free|ogs_pool_id_free)\s*\(\s*&?[A-Za-z_][\w>.\-]*\s*,\s*'
    r'([A-Za-z_][A-Za-z0-9_]*(?:(?:->|\.)[A-Za-z_][A-Za-z0-9_]*)*)\s*\)\s*;')


# v3: adı "remove/destroy" olan her fonksiyon argümanını serbest bırakmaz.
# Tanımı kod tabanında bulunursa gövdesine bakılır (1-2 seviye): argüman
# gerçekten free/pool_free'ye (ya da başka bir serbest bırakıcıya) gidiyor mu?
TEMEL = {"ogs_free", "free", "talloc_free", "ogs_pkbuf_free"}
_TANIM = {}

def _tanimlari_yukle(kok):
    if _TANIM:
        return
    for k, dz, ds in os.walk(kok):
        if any(x in k for x in ("/subprojects", "/build", "/.git")):
            continue
        for d in ds:
            if not d.endswith(".c"):
                continue
            try:
                t = open(os.path.join(k, d), errors="replace").read()
            except OSError:
                continue
            for m in re.finditer(r"^[A-Za-z_][\w \t\*]*?\b([a-z0-9_]+)\s*\(([^)]*)\)\s*\n\{", t, re.M):
                ad = m.group(1)
                son = t.find("\n}", m.end())
                govde = t[m.end():son if son > 0 else m.end() + 4000]
                ilk = m.group(2).split(",")[0].strip()
                pm = re.search(r"([A-Za-z_]\w*)\s*$", ilk)
                if pm:
                    _TANIM.setdefault(ad, (pm.group(1), govde))

def serbest_birakir_mi(fn, derinlik=0):
    if fn in TEMEL:
        return True
    if fn not in _TANIM or derinlik > 2:
        return None              # bilinmiyor -> aday tutulur (temkinli)
    param, govde = _TANIM[fn]
    p = re.escape(param)
    # v4: argümanın kendisi serbest bırakılmalı (alanları değil): "free(p)" veya
    # "ogs_pool_free(&havuz, p)"; "ogs_free(p->alan)" içerik temizliğidir.
    if re.search(r"\b(ogs_free|free|talloc_free)\s*\(\s*" + p + r"\s*\)", govde) or \
       re.search(r"\b(ogs_pool_free|ogs_pool_id_free)\s*\([^,;]*,\s*" + p + r"\s*\)", govde):
        return True
    for m in re.finditer(r"\b([a-z0-9_]+_(?:destroy|free|remove|delete|release))\s*\(\s*" + p + r"\s*\)", govde):
        if m.group(1) != fn and serbest_birakir_mi(m.group(1), derinlik + 1):
            return True
    return False

def tara(yol):
    try:
        satirlar = open(yol, errors="replace").read().split("\n")
    except OSError:
        return []
    adaylar = []
    for i, s in enumerate(satirlar):
        m = SERBEST.search(s) or HAVUZ.search(s)
        if not m:
            continue
        fn, var = m.group(1), m.group(2)
        if var in ("NULL",):
            continue
        if fn not in ("ogs_pool_free", "ogs_pool_id_free") and serbest_birakir_mi(fn) is False:
            continue                          # v3: tanımı var ve serbest bırakmıyor
        if "->" in var or "." in var:
            # v4: serbest bırakılmış alanın her okunuşu kullanım (atama hariç)
            kullanim = re.compile(r'\b' + re.escape(var) + r'\b(?!\s*=(?!=))')
        else:
            kullanim = re.compile(r'\b' + re.escape(var) + r'\s*(->|\[)|\*\s*' + re.escape(var) + r'\b')
        yeniden = re.compile(r'\b' + re.escape(var) + r'\s*=(?!=)')
        derinlik = 0
        for j in range(i + 1, min(i + 1 + PENCERE, len(satirlar))):
            t = satirlar[j]
            kod = t.split("//")[0]
            # v2: yorum satırları desene uymasın (ör. "/* subscription_data is invalid */")
            kod = re.sub(r"/\*.*?\*/", "", kod)
            if kod.strip().startswith(("*", "/*")):
                continue
            # v2: serbest bırakma ile kullanım arasında 'else' varsa farklı dal -> güvenli
            if re.search(r"\belse\b", kod):
                break
            derinlik += kod.count("{") - kod.count("}")
            if derinlik < 0:          # blok kapandı
                break
            if yeniden.search(kod):    # yeniden atandı -> güvenli
                break
            kok_degisken = re.match(r"[A-Za-z_]\w*", var).group(0)
            if re.search(r"for_each\w*\s*\([^)]*\b" + re.escape(kok_degisken) + r"\b", kod):
                break                  # v4: döngü makrosu kök değişkeni yeniden atıyor
            if re.search(r'\breturn\b|\bgoto\b|\bbreak\b|\bcontinue\b', kod) and not kullanim.search(kod):
                break
            if kullanim.search(kod):
                adaylar.append({"dosya": yol, "satir_serbest": i + 1,
                                "satir_kullanim": j + 1, "fonksiyon": fn,
                                "degisken": var,
                                "serbest": s.strip(), "kullanim": t.strip()})
                break
    return adaylar

_tanimlari_yukle(KOK)
tum = []
for kok, dizinler, dosyalar in os.walk(KOK):
    if any(x in kok for x in ("/subprojects", "/build", "/.git", "/tests", "/asn1c", "/openapi/model")):
        continue
    for d in dosyalar:
        if d.endswith(".c"):
            tum += tara(os.path.join(kok, d))

json.dump(tum, sys.stdout, ensure_ascii=False, indent=1)
print(f"\n# aday sayisi: {len(tum)}", file=sys.stderr)
