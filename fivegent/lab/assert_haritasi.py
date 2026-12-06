#!/usr/bin/env python3
"""Ağdan erişilebilir ASSERT haritası (modelsiz): bir ağ fonksiyonunun kodundaki her süreç-sonlandıran assert için
(1) hangi işlevde olduğu, (2) ağ giriş işleyicisinden çağrı grafiğiyle ERİŞİLEBİLİR olup olmadığı (en kısa yol),
(3) koşulunun MESAJ VERİSİNE bağlı görünüp görünmediği (sezgisel) çıkarılır. Çıktı, durumcu ajanına "assert" odağında
aday listesi olarak verilir; kanıt yine yalnız canlı süreçten gelir.

Sınırlar (bilinerek): çağrı grafiği metin tabanlıdır (işlev işaretçileri ve makrolar kaçabilir); veri bağımlılığı sezgiseldir.
"Erişilemez" etiketi "kesin güvenli" demek değildir; yalnız bu çözümlemenin yol bulamadığını söyler.
"""
import argparse
import collections
import json
import os
import re

ASSERT = re.compile(r"\b(ogs_assert|ogs_fatal|ogs_assert_if_reached)\s*\(")
TANIM = re.compile(r"^(?:static\s+|inline\s+|const\s+|unsigned\s+|struct\s+)*[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\([^;]*$")
CAGRI = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
ANAHTAR = {"if", "for", "while", "switch", "return", "sizeof", "defined", "ogs_assert", "ogs_expect", "ogs_error", "ogs_debug",
           "ogs_warn", "ogs_info", "ogs_fatal", "ogs_list_for_each", "ogs_list_for_each_safe", "ogs_min", "ogs_max"}
# mesaj verisinden gelen alanlara işaret eden sözcükler
VERI = re.compile(r"\b(req|rsp|message|msg|pfcp_message|tlv|ie|presence|len|data|f_teid|f_seid|ue_ip|pdi|"
                  r"create_\w+|update_\w+|remove_\w+|num_of_\w+|\w+_id|teid|seid|cause|type)\b")
KAYNAK = re.compile(r"(ogs_pool_\w+|ogs_calloc|ogs_malloc|ogs_strdup|ogs_pkbuf_alloc|ogs_hash_make|_alloc|_add\b|_new\b)")


def islevler(dosya):
    """(ad, baş_satır, son_satır, gövde satırları) — sütun 0'da açılan/kapanan küme parantezine göre."""
    satir = open(dosya, errors="replace").read().splitlines()
    out, i = [], 0
    while i < len(satir):
        m = TANIM.match(satir[i])
        if m and not satir[i].startswith((" ", "\t", "#", "/", "*")):
            j = i
            while j < len(satir) and not satir[j].startswith("{") and j - i < 8:
                if satir[j].rstrip().endswith(";"):
                    break
                j += 1
            if j < len(satir) and satir[j].startswith("{"):
                k = j + 1
                while k < len(satir) and not satir[k].startswith("}"):
                    k += 1
                out.append((m.group(1), i + 1, k + 1, satir[j:k + 1]))
                i = k + 1
                continue
        i += 1
    return out


def harita(kaynak, dizinler, giris_desenleri):
    tanim, govde, assertler = {}, {}, []
    for d in dizinler:
        for kok, _, dosyalar in os.walk(os.path.join(kaynak, d)):
            for f in dosyalar:
                if not f.endswith(".c") or f in ("message.c",) or "test" in kok:
                    continue
                yol = os.path.join(kok, f)
                g = os.path.relpath(yol, kaynak)
                for ad, bas, son, gov in islevler(yol):
                    tanim[ad] = (g, bas)
                    govde[ad] = gov
                    for n, l in enumerate(gov):
                        m = ASSERT.search(l)
                        if not m or l.strip().startswith(("//", "*", "#define")):
                            continue
                        # çok satırlı koşulu birleştir
                        kosul, k = l[m.end():], n
                        while kosul.count("(") + 1 > kosul.count(")") and k + 1 < len(gov) and k - n < 5:
                            k += 1; kosul += " " + gov[k].strip()
                        kosul = kosul.strip().rstrip(";").rstrip(")").strip()
                        assertler.append({"dosya": g, "satir": bas + n + (gov is not None and 0), "islev": ad,
                                          "makro": m.group(1), "kosul": kosul[:200], "metin": l.strip()[:200]})
    # satır numarası düzeltmesi: gövde '{' satırından başlıyor
    for a in assertler:
        g, bas = tanim[a["islev"]]
        gov = govde[a["islev"]]
        tam = open(os.path.join(kaynak, g), errors="replace").read().splitlines()
        a["satir"] = next((i + 1 for i in range(bas - 1, min(len(tam), bas - 1 + len(gov) + 12)) if tam[i].strip() == a["metin"]),
                          a["satir"])
    # çağrı grafiği: işlev -> çağırdıkları (yalnız tanımı bilinenler)
    cagirir = {ad: {c for l in gov for c in CAGRI.findall(l) if c in tanim and c != ad and c not in ANAHTAR}
               for ad, gov in govde.items()}
    girisler = [ad for ad in tanim if any(re.match(d, ad) for d in giris_desenleri)]
    # girişlerden ileri BFS: her işleve en kısa yol
    yol = {g: [g] for g in girisler}
    q = collections.deque(girisler)
    while q:
        u = q.popleft()
        for v in cagirir.get(u, ()):
            if v not in yol:
                yol[v] = yol[u] + [v]
                q.append(v)
    for a in assertler:
        p = yol.get(a["islev"])
        a["erisilebilir"] = bool(p)
        a["yol"] = p[:8] if p else None
        k = a["kosul"]
        a["veri_bagimli"] = bool(VERI.search(k))
        a["kaynak_tukenmesi"] = bool(KAYNAK.search(k)) or bool(re.fullmatch(r"\w+", k) and re.search(
            r"\b%s\s*=\s*\w*(alloc|add|new|calloc|pool)" % re.escape(k), " ".join(govde[a["islev"]])))
        a["makro_kosulsuz"] = a["makro"] in ("ogs_fatal", "ogs_assert_if_reached")
        # yalın parametre ön koşulu (ogs_assert(req)): çağıran sözleşmesi, mesaj içeriği değil
        imza = open(os.path.join(kaynak, tanim[a["islev"]][0]), errors="replace").read().splitlines()[
            tanim[a["islev"]][1] - 1: tanim[a["islev"]][1] + 4]
        a["parametre_onkosulu"] = bool(re.fullmatch(r"\w+", k) and re.search(r"\b%s\b" % re.escape(k), " ".join(imza)))
        a["gonderim"] = "send_" in k or "_send" in k
        a["puan"] = (3 if a["erisilebilir"] else 0) + (2 if a["veri_bagimli"] else 0) + (1 if a["makro_kosulsuz"] else 0) \
            - (1 if a["kaynak_tukenmesi"] else 0) - (3 if a["parametre_onkosulu"] else 0) - (2 if a["gonderim"] else 0)
    assertler.sort(key=lambda a: (-a["puan"], len(a["yol"] or [0] * 99), a["dosya"], a["satir"]))
    return {"giris_islevleri": sorted(girisler), "islev_sayisi": len(tanim), "assert_sayisi": len(assertler),
            "erisilebilir": sum(a["erisilebilir"] for a in assertler),
            "erisilebilir_veri_bagimli": sum(a["erisilebilir"] and a["veri_bagimli"] for a in assertler),
            "assertler": assertler}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaynak", default="/tmp/open5gs_fuzz_build/open5gs")
    ap.add_argument("--dizin", default="src/upf,lib/pfcp")
    ap.add_argument("--giris", default=r"upf_n4_handle_\w+,upf_pfcp_state_\w+")
    ap.add_argument("--cikti", required=True)
    a = ap.parse_args()
    h = harita(a.kaynak, a.dizin.split(","), a.giris.split(","))
    json.dump(h, open(a.cikti, "w"), ensure_ascii=False, indent=1)
    print("işlev %d, assert %d, erişilebilir %d, erişilebilir+veri bağımlı %d; giriş: %s" % (
        h["islev_sayisi"], h["assert_sayisi"], h["erisilebilir"], h["erisilebilir_veri_bagimli"], ", ".join(h["giris_islevleri"])))
    for x in h["assertler"][:25]:
        print("  %d %s:%d %s(%s) [%s]" % (x["puan"], x["dosya"], x["satir"], x["islev"], x["kosul"][:60],
                                         " > ".join(x["yol"] or [])[:110]))


if __name__ == "__main__":
    main()
